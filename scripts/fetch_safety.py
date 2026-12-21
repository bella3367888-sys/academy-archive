#!/usr/bin/env python3
"""어린이 안전 데이터 수집기 — 전국 어린이보호구역(스쿨존·CCTV) + 전국 어린이놀이시설.

1) 전국어린이보호구역표준데이터 (data.go.kr/data/15012891/standard.do)
   - 로그인·승인 없이 data.go.kr 표준데이터 배포 API(/download/columList.json → /download/standard.json)로
     전국 스쿨존을 받는다.  대상시설명·시설종류·도로명/지번주소·위경도·관할경찰서·CCTV 설치여부/대수·도로폭·기준일자
   - 결과: data/safety_extra.json 의 zones[]

2) 전국 어린이놀이시설 (표준데이터 15139210 / 오픈API 15124519)
   - 표준데이터 페이지에는 파일 다운로드가 없고(행 0), 행정안전부_전국어린이놀이시설정보서비스
     (https://apis.data.go.kr/1741000/pfc3/getPfctInfo3)는 활용신청 승인이 있어야 키가 열린다.
   - DATA_GO_KR_KEY 로 호출을 시도해 성공하면 playgrounds[] 에 합치고,
     미등록(403 SERVICE_KEY_IS_NOT_REGISTERED_ERROR)이면 meta 에 상태·활용신청 URL 만 남긴다.

결과
  data/safety_extra.json   {"zones": [...], "playgrounds": [...]}
  data/safety_meta.json    수집 시각·출처·건수·놀이시설 상태
  data/raw/safety_raw/     원본 JSON (git 제외)

쓰는 법
  python3 scripts/fetch_safety.py            # 원본이 있으면 그대로 사용
  python3 scripts/fetch_safety.py --force    # 원본을 다시 내려받음
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "safety_raw"
OUT = ROOT / "data" / "safety_extra.json"
OUT_META = ROOT / "data" / "safety_meta.json"
COORDS_PATH = ROOT / "data" / "region_coords.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")

ZONE_PK = "15012891"
ZONE_PAGE = f"https://www.data.go.kr/data/{ZONE_PK}/standard.do"
ZONE_RAW = RAW / "어린이보호구역_표준데이터.json"

PLAY_OPENAPI_PK = "15124519"
PLAY_OPENAPI_PAGE = f"https://www.data.go.kr/data/{PLAY_OPENAPI_PK}/openapi.do"
PLAY_STANDARD_PAGE = "https://www.data.go.kr/data/15139210/standard.do"
PLAY_API_URL = "https://apis.data.go.kr/1741000/pfc3/getPfctInfo3"
PLAY_RAW = RAW / "어린이놀이시설_API.json"

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]
SHORT_SIDO = {
    "서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "광주": "광주광역시",
    "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원": "강원특별자치도",
    "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
    "경남": "경상남도", "제주": "제주특별자치도",
}
GWANGJU_GU = {"동구", "서구", "남구", "북구", "광산구"}


def clean(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def load_valid() -> set[str]:
    return set(json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"].keys())


def sido_of(tok: str):
    if tok in SIDO_ORDER:
        return tok
    if tok in SHORT_SIDO:
        return SHORT_SIDO[tok]
    if "전남광주" in tok:
        return "전남광주통합특별시"
    return None


def match_region(addr: str, instt: str, org: str, valid: set[str]):
    """주소·기관명 문자열에서 (시도, 시군구, slug) 를 사이트의 235개 시·군·구 키로 맞춘다."""
    toks = (clean(instt) + " " + clean(addr)).split()
    sido, idx = None, -1
    for i, t in enumerate(toks[:4]):
        s = sido_of(t)
        if s:
            sido, idx = s, i
            break
    if not sido:
        return "", "", ""
    if sido == "전남광주통합특별시":
        nxt = toks[idx + 1] if idx + 1 < len(toks) else ""
        sido = "광주광역시" if nxt in GWANGJU_GU else "전라남도"
    if sido == "세종특별자치시":
        return sido, "세종특별자치시", "세종특별자치시-세종특별자치시"
    head = clean(addr)[:30] + " " + clean(instt) + " " + clean(org)
    best = ""
    for k in valid:
        if not k.startswith(sido + "-"):
            continue
        g = k.split("-", 1)[1]
        if g and g in head and len(g) > len(best):
            best = g
    if best:
        return sido, best, f"{sido}-{best}"
    return sido, "", ""


def fetch_school_zones(session: requests.Session, force: bool = False) -> list[dict]:
    """data.go.kr 표준데이터 배포 API — columList.json 으로 헤더/총건수, standard.json 으로 페이지별 레코드."""
    RAW.mkdir(parents=True, exist_ok=True)
    if ZONE_RAW.exists() and ZONE_RAW.stat().st_size > 10000 and not force:
        return json.loads(ZONE_RAW.read_text(encoding="utf-8"))
    hdr = session.get("https://www.data.go.kr/download/columList.json",
                      params={"pk": ZONE_PK, "ext": "CSV"}, timeout=30,
                      headers={"Referer": ZONE_PAGE}).json()
    total = int(hdr.get("totalCount") or 0)
    tv = hdr["tableVO"]
    rows: list[dict] = []
    page = 1
    while True:
        params = [("publicDataPk", ZONE_PK), ("totalCount", str(total)), ("svcTableNm", tv["svcTableNm"]),
                  ("perPage", "10000"), ("page", str(page))]
        for col in tv["colNmList"]:
            params.append(("colNmList", col))
        r = session.get("https://www.data.go.kr/download/standard.json", params=params, timeout=180,
                        headers={"Referer": ZONE_PAGE})
        r.raise_for_status()
        data = r.json()
        if not data:
            break
        rows.extend(data)
        if len(rows) >= total:
            break
        page += 1
        time.sleep(0.3)
    ZONE_RAW.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def try_playground_api(session: requests.Session, key: str, force: bool = False) -> dict:
    """놀이시설 오픈API 시도. 성공하면 원본 저장, 실패(키 미등록 등)하면 상태만 돌려준다."""
    status = {"ok": False, "url": PLAY_API_URL, "apply_url": PLAY_OPENAPI_PAGE,
              "standard_url": PLAY_STANDARD_PAGE, "message": ""}
    if PLAY_RAW.exists() and PLAY_RAW.stat().st_size > 1000 and not force:
        status["ok"] = True
        return status
    if not key:
        status["message"] = "DATA_GO_KR_KEY 없음 — 활용신청 후 키 필요"
        return status
    try:
        r = session.get(PLAY_API_URL, params={"serviceKey": key, "pageNo": 1, "numOfRows": 5}, timeout=40)
        j = r.json()
    except Exception as e:  # noqa: BLE001
        status["message"] = f"호출 실패: {type(e).__name__}"
        return status
    if isinstance(j, dict) and "OpenAPI_ServiceResponse" in j:
        hdr = j["OpenAPI_ServiceResponse"].get("cmmMsgHeader") or {}
        status["code"] = hdr.get("returnReasonCode", "")
        status["message"] = f"{hdr.get('errMsg', '')} — {hdr.get('returnAuthMsg', '')}".strip(" —")
        return status
    # 성공: 전체 페이지 수집 (numOfRows 최대 1000)
    items: list[dict] = []
    page = 1
    while True:
        rr = session.get(PLAY_API_URL, params={"serviceKey": key, "pageNo": page, "numOfRows": 1000}, timeout=90)
        jj = rr.json()
        body = jj.get("response", {}).get("body") or jj.get("body") or {}
        its = (body.get("items") or {})
        if isinstance(its, dict):
            its = its.get("item") or []
        if isinstance(its, dict):
            its = [its]
        if not its:
            break
        items.extend(its)
        total = int(body.get("totalCount") or 0)
        if len(items) >= total:
            break
        page += 1
        time.sleep(0.1)
    if items:
        PLAY_RAW.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        status["ok"] = True
        status["count"] = len(items)
    return status


def parse_int(v):
    s = clean(v).replace(",", "")
    return int(s) if s.isdigit() else None


def normalize_zones(rows: list[dict], valid: set[str]) -> list[dict]:
    # 같은 이름·주소의 중복(기준일만 다른 행 등)은 최신 기준일 → CCTV 대수 많은 쪽만 남긴다
    best: dict[tuple, tuple] = {}
    for r in rows:
        name = clean(r.get("TRGET_FCLTY_NM"))
        addr = clean(r.get("RDNMADR")) or clean(r.get("LNMADR"))
        if not name or not addr:
            continue
        try:
            lat = round(float(clean(r.get("LATITUDE"))), 6)
            lng = round(float(clean(r.get("LONGITUDE"))), 6)
        except ValueError:
            continue
        if not lat or not lng:
            continue
        ref = clean(r.get("REFERENCE_DATE"))
        cy = clean(r.get("CCTV_YN")).upper()
        cn = parse_int(r.get("CCTV_NUMBER"))
        score = (ref, cn if cn is not None else -1)
        key = (name, addr)
        if key not in best or score > best[key][0]:
            best[key] = (score, r, lat, lng, cy, cn, ref, addr)
    out = []
    for (_score, r, lat, lng, cy, cn, ref, addr) in best.values():
        org = clean(r.get("INSTITUTION_NM"))
        instt = clean(r.get("INSTT_NM"))
        sido, sigungu, slug = match_region(clean(r.get("RDNMADR")) or clean(r.get("LNMADR")), instt, org, valid)
        if not slug:
            continue
        out.append({
            "n": clean(r.get("TRGET_FCLTY_NM")), "kd": clean(r.get("FCLTY_KND")),
            "a": clean(r.get("RDNMADR")) or clean(r.get("LNMADR")), "jb": clean(r.get("LNMADR")),
            "lat": lat, "lng": lng, "org": org, "instt": instt,
            "pol": clean(r.get("CMPTNC_POLCSTTN_NM")), "cy": "Y" if cy == "Y" else "N",
            "cn": cn if cn is not None else (0 if cy != "Y" else None),
            "w": clean(r.get("PRTCAREA_RW")), "zy": clean(r.get("CHLD_PRTN_ZON_YN")),
            "ref": ref, "sido": sido, "sigungu": sigungu, "slug": slug,
        })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["kd"], x["n"], x["a"]))
    for i, z in enumerate(out):
        z["i"] = f"z{i}"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="원본을 다시 내려받는다")
    args = ap.parse_args()

    valid = load_valid()
    session = requests.Session()
    session.headers.update({"User-Agent": UA})

    print("전국 어린이보호구역 표준데이터 내려받는 중 ...")
    raw_zones = fetch_school_zones(session, force=args.force)
    zones = normalize_zones(raw_zones, valid)
    print(f"  원본 {len(raw_zones):,}행 → 중복 정리·지역매칭 {len(zones):,}곳")

    print("전국 어린이놀이시설 API 확인 중 ...")
    play_status = try_playground_api(session, os.environ.get("DATA_GO_KR_KEY", "").strip(), force=args.force)
    print(f"  놀이시설: {'성공 ' + str(play_status.get('count', 0)) + '건' if play_status['ok'] else '미승인 — ' + play_status['message']}")
    playgrounds: list[dict] = []
    if play_status["ok"] and PLAY_RAW.exists():
        for raw in json.loads(PLAY_RAW.read_text(encoding="utf-8")):
            nm = clean(raw.get("pfctNm") or raw.get("fcltNm") or raw.get("놀이시설명"))
            addr = clean(raw.get("ronaDaddr") or raw.get("rnDaddr") or raw.get("roadNmAddr") or raw.get("lotaAddr"))
            try:
                lat = round(float(raw.get("lat") or raw.get("latitude") or 0), 6)
                lng = round(float(raw.get("lot") or raw.get("lon") or raw.get("longitude") or 0), 6)
            except ValueError:
                continue
            sido, sigungu, slug = match_region(addr, clean(raw.get("ctprvnNm") or ""), "", valid)
            if not nm or not slug:
                continue
            playgrounds.append({"n": nm, "a": addr, "lat": lat, "lng": lng, "sido": sido, "sigungu": sigungu, "slug": slug})
        playgrounds.sort(key=lambda x: (x["sido"], x["sigungu"], x["n"]))
        for i, p in enumerate(playgrounds):
            p["i"] = f"p{i}"

    OUT.write_text(json.dumps({"zones": zones, "playgrounds": playgrounds}, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    cctv_yes = sum(1 for z in zones if z["cy"] == "Y")
    cctv_total = sum(z["cn"] or 0 for z in zones)
    meta = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "zones": len(zones),
        "zones_cctv_installed": cctv_yes,
        "zones_cctv_total": cctv_total,
        "playgrounds": len(playgrounds),
        "by_kind": {},
        "sources": [
            {"title": "전국어린이보호구역표준데이터", "url": ZONE_PAGE, "pk": ZONE_PK, "rows": len(zones)},
            {"title": "행정안전부_전국어린이놀이시설정보서비스", "url": PLAY_OPENAPI_PAGE, "pk": PLAY_OPENAPI_PK,
             "endpoint": PLAY_API_URL, "status": play_status},
        ],
    }
    kinds: dict[str, int] = {}
    for z in zones:
        kinds[z["kd"]] = kinds.get(z["kd"], 0) + 1
    meta["by_kind"] = dict(sorted(kinds.items(), key=lambda kv: -kv[1]))
    OUT_META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"data/safety_extra.json  스쿨존 {len(zones):,}곳 (CCTV 설치 {cctv_yes:,}곳 · {cctv_total:,}대) · 놀이시설 {len(playgrounds):,}곳")


if __name__ == "__main__":
    main()
