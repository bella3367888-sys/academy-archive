#!/usr/bin/env python3
"""data.go.kr 전국 통합 돌봄 파일데이터 3종 수집기 (로그인·승인 불필요).

  공동육아나눔터   한국건강가정진흥원_전국 공동육아나눔터 기관현황   (data.go.kr/data/15055830/fileData.do)
  아이돌봄서비스   한국건강가정진흥원_아이돌봄서비스제공기관        (data.go.kr/data/15063160/fileData.do)
  틈새돌봄(거점)   교육부_시도별 거점형 돌봄 기관 현황_틈새돌봄    (data.go.kr/data/15179430/fileData.do)

결과
  data/dolbom_extra.json   정규화 레코드(유형 g · p · h) — 빌드에서 돌봄 탭 235개 지역 JSON 으로 합친다
  data/dolbom_meta.json    수집 시각·출처·건수
  data/raw/care_raw/*.csv  원본 CSV (git 제외)

쓰는 법
  python3 scripts/fetch_care_dolbom.py            # 원본 CSV 가 있으면 그대로 사용
  python3 scripts/fetch_care_dolbom.py --force    # 원본을 다시 내려받음

지역아동센터(2,568→중복 정리 2,488) · 청소년수련시설(325→중복 정리 324)은 scripts/fetch_library.py 가
이미 받아 둔 data/child_centers.json · data/teen_facilities.json 을 쓰고,
초등돌봄교실은 data/schoolinfo.json(학교알리미 방과후 59) + data/neis_schools.json 을 빌드 때 합친다.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "care_raw"
OUT_ITEMS = ROOT / "data" / "dolbom_extra.json"
OUT_META = ROOT / "data" / "dolbom_meta.json"
COORDS_PATH = ROOT / "data" / "region_coords.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

# key: 돌봄 유형 코드 (build_extra.py DOLBOM_KIND 와 같은 코드를 쓴다)
#   g = 공동육아나눔터 · p = 아이돌봄서비스 제공기관 · h = 틈새돌봄(거점형)
DATASETS = [
    {"key": "g", "pk": "15055830", "file": "공동육아나눔터_전국.csv", "title": "한국건강가정진흥원_전국 공동육아나눔터 기관현황", "date": "2025-11-10"},
    {"key": "p", "pk": "15063160", "file": "아이돌봄서비스제공기관_전국.csv", "title": "한국건강가정진흥원_아이돌봄서비스제공기관", "date": "2026-09-22"},
    {"key": "h", "pk": "15179430", "file": "틈새돌봄_전국.csv", "title": "교육부_시도별 거점형 돌봄 기관 현황_틈새돌봄", "date": "2026-12-04"},
]

SHORT_SIDO = {
    "서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "광주": "광주광역시",
    "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원": "강원특별자치도",
    "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
    "경남": "경상남도", "제주": "제주특별자치도",
}


def clean(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def load_valid() -> set[str]:
    return set(json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"].keys())


def match_region(sido_raw: str, sgg_raw: str, addr: str, valid: set[str]):
    """(시도, 시군구, slug) — 사이트의 235개 시·군·구 키에 맞춘다."""
    sido = SHORT_SIDO.get(clean(sido_raw), clean(sido_raw))
    sgg = clean(sgg_raw)
    if sido == "세종특별자치시":
        return "세종특별자치시", "세종특별자치시", "세종특별자치시-세종특별자치시"
    if f"{sido}-{sgg}" in valid:
        return sido, sgg, f"{sido}-{sgg}"
    for tok in sgg.split():
        if f"{sido}-{tok}" in valid:
            return sido, tok, f"{sido}-{tok}"
    # '동두천'처럼 시·군·구 접미사가 빠진 값 → '동두천시' 로 맞춘다
    for k in valid:
        if k.startswith(sido + "-"):
            g = k.split("-", 1)[1]
            if sgg and (g.startswith(sgg) or sgg.startswith(g)):
                return sido, g, k
    # 주소·시군구 문자열 안에 시·군·구 이름이 들어 있는 경우 (예: '경기도 수원시 장안구 ...')
    text = f"{addr} {sgg}"
    best = ""
    for k in valid:
        if k.startswith(sido + "-"):
            g = k.split("-", 1)[1]
            if g and g in text and len(g) > len(best):
                best = g
    if best:
        return sido, best, f"{sido}-{best}"
    return "", "", ""


def download_dataset(ds: dict, session: requests.Session, force: bool = False) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    dest = RAW / ds["file"]
    if dest.exists() and dest.stat().st_size > 1000 and not force:
        return dest
    pk = ds["pk"]
    page_url = f"https://www.data.go.kr/data/{pk}/fileData.do"
    r = session.get(page_url, timeout=30)
    r.raise_for_status()
    m = re.search(r"fn_fileDataDown\('([^']+)',\s*'([^']+)',\s*'([^']*)',\s*'([^']*)',\s*'([^']*)'\)", r.text)
    if not m:
        raise RuntimeError(f"fileData.do {pk}: 다운로드 버튼을 찾지 못했습니다")
    g = m.groups()
    data = {"publicDataPk": g[0], "publicDataDetailPk": g[1], "atchFileId": g[2], "fileDetailSn": g[3], "publicDataTyCode": "PR0051"}
    j = session.post("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do", data=data, timeout=30,
                     headers={"X-Requested-With": "XMLHttpRequest", "Referer": page_url}).json()
    if not j.get("status"):
        raise RuntimeError(f"selectFileDataDownload {pk}: {str(j)[:200]}")
    nm = j["dataSetFileDetailInfo"]["dataNm"]
    url = (f"https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={j['atchFileId']}"
           f"&fileDetailSn={j['fileDetailSn']}&dataNm=" + requests.utils.quote(nm))
    rr = session.get(url, timeout=120, headers={"Referer": page_url})
    rr.raise_for_status()
    if len(rr.content) < 1000:
        raise RuntimeError(f"fileDownload {pk}: 응답이 너무 작습니다 ({len(rr.content)}B)")
    dest.write_bytes(rr.content)
    time.sleep(0.4)
    return dest


def read_csv_rows(path: Path) -> list[dict]:
    raw = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise RuntimeError(f"{path.name}: 인코딩을 해석하지 못했습니다")
    return [dict(r) for r in csv.DictReader(io.StringIO(text))]


def parse_rows(ds: dict, valid: set[str]) -> list[dict]:
    path = RAW / ds["file"]
    rows = read_csv_rows(path)
    out = []
    key = ds["key"]
    for r in rows:
        if key == "g":
            sido_raw, sgg_raw = r.get("시도", ""), r.get("시군구", "")
            addr = clean(r.get("주소(도로명) ") or r.get("주소(도로명)") or "")
            op = clean(r.get("운영기관", ""))
            tel = clean(r.get("연락처", ""))
            sido, sigungu, slug = match_region(sido_raw, sgg_raw, addr, valid)
            if not slug:
                continue
            name = f"{op or sigungu} 공동육아나눔터"
            out.append({"k": "g", "n": name, "a": addr, "t": tel, "op": op, "sido": sido, "sigungu": sigungu, "slug": slug, "rf": ds["date"]})
        elif key == "p":
            sido_raw, sgg_raw = r.get("시도", ""), r.get("시군구", "")
            sido, sigungu, slug = match_region(sido_raw, sgg_raw, "", valid)
            if not slug:
                continue
            name = clean(r.get("센터명", ""))
            out.append({"k": "p", "n": name, "a": f"{sido} {sigungu}", "t": clean(r.get("대표번호", "")),
                        "fx": clean(r.get("팩스번호", "")), "sido": sido, "sigungu": sigungu, "slug": slug, "rf": ds["date"]})
        elif key == "h":
            sido_raw = r.get("지역", "")
            addr = clean(r.get("상세 주소", ""))
            toks = addr.split()
            sgg_raw = toks[1] if len(toks) > 1 else ""
            sido, sigungu, slug = match_region(sido_raw, sgg_raw, addr, valid)
            if not slug:
                continue
            out.append({"k": "h", "n": clean(r.get("기관명", "")), "a": addr, "t": clean(r.get("전화번호", "")),
                        "dt": clean(r.get("돌봄 유형", "")), "ft": clean(r.get("기관 유형", "")), "fd": clean(r.get("설립 유형", "")),
                        "sido": sido, "sigungu": sigungu, "slug": slug, "rf": ds["date"]})
    # 같은 유형·이름·주소 중복 정리
    seen = set()
    uniq = []
    for it in out:
        k = (it["k"], it["n"], it["a"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(it)
    return uniq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="원본 CSV 를 다시 내려받는다")
    args = ap.parse_args()

    valid = load_valid()
    session = requests.Session()
    session.headers.update({"User-Agent": UA})

    items = []
    sources = []
    for ds in DATASETS:
        path = download_dataset(ds, session, force=args.force)
        rows = parse_rows(ds, valid)
        items.extend(rows)
        sources.append({"key": ds["key"], "pk": ds["pk"], "title": ds["title"], "url": f"https://www.data.go.kr/data/{ds['pk']}/fileData.do",
                        "rows": len(rows), "file": path.name})
        print(f"  {ds['title']} → {len(rows):,}건")

    OUT_ITEMS.write_text(json.dumps({"items": items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(items),
        "by_type": {k: sum(1 for x in items if x["k"] == k) for k in ("g", "p", "h")},
        "sources": sources,
    }
    OUT_META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"data/dolbom_extra.json {len(items):,}건 · {OUT_ITEMS.stat().st_size / 1024:.0f}KB")


if __name__ == "__main__":
    main()
