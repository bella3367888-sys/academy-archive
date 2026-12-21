#!/usr/bin/env python3
"""공공데이터포털(data.go.kr) 표준데이터 OpenAPI 수집기.

  도서관   tn_pubr_public_lbrry_api                → data/library.json
  돌봄     tn_pubr_public_local_child_center_api   → data/child_centers.json
           tn_pubr_public_teen_training_fclt_api    → data/teen_facilities.json
  체육     서울올림픽기념국민체육진흥공단 전국체육시설 정보
           apis.data.go.kr/B551014/SRVC_API_SFMS_FACI/TODZ_API_SFMS_FACI → data/sports_facilities.json

환경변수
  DATA_GO_KR_KEY   공공데이터포털 인증키 (볼트의 이름 있는 비밀값)
  CARE_ONLY        library | care 중 하나만 실행 (선택)
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

DATA_KEY = os.environ.get("DATA_GO_KR_KEY", "").strip()
COORDS_PATH = Path("data/region_coords.json")
LIB_OUT = Path("data/library.json")
CHILD_OUT = Path("data/child_centers.json")
TEEN_OUT = Path("data/teen_facilities.json")
SPORT_OUT = Path("data/sports_facilities.json")
META_OUT = Path("data/care_meta.json")

STD_API = "https://api.data.go.kr/openapi/{ep}"
SPORT_API = "https://apis.data.go.kr/B551014/SRVC_API_SFMS_FACI/TODZ_API_SFMS_FACI"

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]
SIDO_ALIAS = {
    "서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "광주": "광주광역시",
    "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "세종특별자치시": "세종특별자치시",
    "경기": "경기도", "경기도": "경기도", "강원": "강원특별자치도", "강원도": "강원특별자치도", "강원특별자치도": "강원특별자치도",
    "충북": "충청북도", "충청북도": "충청북도", "충남": "충청남도", "충청남도": "충청남도",
    "전북": "전북특별자치도", "전라북도": "전북특별자치도", "전북특별자치도": "전북특별자치도",
    "전남": "전라남도", "전라남도": "전라남도", "경북": "경상북도", "경상북도": "경상북도",
    "경남": "경상남도", "경상남도": "경상남도", "제주": "제주특별자치도", "제주도": "제주특별자치도", "제주특별자치도": "제주특별자치도",
    "전남광주통합특별시": None, "전남광주특별자치도": None,
}
GWANGJU_GU = {"동구", "서구", "남구", "북구", "광산구"}


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def num(v):
    s = clean(v).replace(",", "")
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return 0


def fnum(v):
    s = clean(v)
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def load_valid() -> set[str]:
    return set(json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"].keys())


def region_of(sido_raw: str, sgg_raw: str, valid: set[str], addr: str = "") -> tuple[str, str, str]:
    """(시도, 시군구, slug). 데이터 포털의 시도/시군구 문자열을 사이트 235개 지역 키에 맞춘다."""
    sido_raw = clean(sido_raw)
    sgg_raw = clean(sgg_raw)
    TYPO = {"깅화군": "강화군", "없음": "", "-": "", "세종시": "세종특별자치시"}
    sgg_raw = TYPO.get(sgg_raw, sgg_raw)
    if sido_raw == "전남광주통합특별시" and not sgg_raw:
        # 시군구 칸이 비어 있고 주소가 '전남광주통합특별시 광산구 …' 처럼 오는 경우
        for t in (addr or "").replace(",", " ").split():
            if t in GWANGJU_GU:
                sgg_raw = t
                break
    if sido_raw == "인천광역시" and sgg_raw == "남구":
        sgg_raw = "미추홀구"  # 2018년 '인천 남구 → 미추홀구' 개칭
    if sido_raw not in SIDO_ALIAS and sido_raw:
        # '전남광주통합특별시' 변형
        if "전남광주" in sido_raw:
            sido_raw = "전남광주통합특별시"
        else:
            for k, v in SIDO_ALIAS.items():
                if sido_raw.startswith(k) and v:
                    sido_raw = v
                    break
    if sido_raw == "전남광주통합특별시":
        sido = "광주광역시" if sgg_raw in GWANGJU_GU else "전라남도"
    else:
        sido = SIDO_ALIAS.get(sido_raw, "") or (sido_raw if sido_raw in SIDO_ORDER else "")
    if not sido:
        return "", sgg_raw, ""
    if not sgg_raw and sido == "세종특별자치시":
        return sido, "세종특별자치시", "세종특별자치시-세종특별자치시"
    cands = [sgg_raw]
    if " " in sgg_raw:
        cands.append(sgg_raw.split()[0])
    for c in cands:
        if c and f"{sido}-{c}" in valid:
            return sido, c, f"{sido}-{c}"
    # 주소 문자열에서 시군구 찾기(예: 시군구 칸에 '하양읍'만 적힌 경우 → 주소의 '경산시')
    text = f"{addr} {sgg_raw}"
    best = ""
    for k in valid:
        if k.startswith(sido + "-"):
            g = k.split("-", 1)[1]
            if g and g in text and len(g) > len(best):
                best = g
    if best:
        return sido, best, f"{sido}-{best}"
    # 부분 일치
    for k in valid:
        if k.startswith(sido + "-"):
            g = k.split("-", 1)[1]
            if g and sgg_raw and (g in sgg_raw or sgg_raw in g):
                return sido, g, k
    return sido, sgg_raw, f"{sido}-{sgg_raw}"


def fetch_std(ep: str, session: requests.Session) -> list[dict]:
    """표준데이터 OpenAPI(공통 응답구조) 전체 페이지 수집."""
    url = STD_API.format(ep=ep)
    items: list[dict] = []
    page = 1
    total = None
    while True:
        params = {"serviceKey": DATA_KEY, "pageNo": page, "numOfRows": 1000, "type": "json"}
        data = None
        for attempt in range(4):
            try:
                r = session.get(url, params=params, timeout=120)
                r.raise_for_status()
                data = r.json()
                break
            except Exception:  # noqa: BLE001
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))
        body = data.get("body") or {}
        if total is None:
            total = int(body.get("totalCount") or 0)
        its = (body.get("items") or {}).get("item") or []
        if isinstance(its, dict):
            its = [its]
        if not its:
            break
        items.extend(its)
        if len(items) >= total or len(its) < 1000:
            break
        page += 1
        time.sleep(0.05)
    return items


def build_library(valid: set[str]) -> list[dict]:
    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    rows = fetch_std("tn_pubr_public_lbrry_api", session)
    out = []
    for r in rows:
        sido, sgg, slug = region_of(r.get("ctprvnNm"), r.get("signguNm"), valid, clean(r.get("rdnmadr")))
        out.append({
            "name": clean(r.get("lbrryNm")),
            "sido": sido, "sigungu": sgg, "slug": slug,
            "type": clean(r.get("lbrrySe")),
            "close": clean(r.get("closeDay")),
            "wkO": clean(r.get("weekdayOperOpenHhmm")), "wkC": clean(r.get("weekdayOperColseHhmm")),
            "satO": clean(r.get("satOperOperOpenHhmm")), "satC": clean(r.get("satOperCloseHhmm")),
            "holO": clean(r.get("holidayOperOpenHhmm")), "holC": clean(r.get("holidayCloseOpenHhmm")),
            "seats": num(r.get("seatCo")), "books": num(r.get("bookCo")),
            "serials": num(r.get("pblictnCo")), "nonbooks": num(r.get("noneBookCo")),
            "loanN": num(r.get("lonCo")), "loanDays": num(r.get("lonDaycnt")),
            "addr": clean(r.get("rdnmadr")), "org": clean(r.get("operInstitutionNm")),
            "tel": clean(r.get("phoneNumber")), "home": clean(r.get("homepageUrl")),
            "lat": fnum(r.get("latitude")), "lng": fnum(r.get("longitude")),
            "ref": clean(r.get("referenceDate")),
        })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["type"], x["name"]))
    LIB_OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"도서관 {len(out):,}곳 저장 → {LIB_OUT}")
    return out


def build_child(valid: set[str]) -> list[dict]:
    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    rows = fetch_std("tn_pubr_public_local_child_center_api", session)
    out = []
    for r in rows:
        sido, sgg, slug = region_of(r.get("ctpvNm"), r.get("sggNm"), valid,
                                    clean(r.get("lctnRoadNm")) + " " + clean(r.get("lctnLotnoAddr")))
        out.append({
            "name": clean(r.get("cntrNm")),
            "sido": sido, "sigungu": sgg, "slug": slug,
            "addr": clean(r.get("lctnRoadNm")) or clean(r.get("lctnLotnoAddr")),
            "addr2": clean(r.get("lctnLotnoAddr")),
            "lat": fnum(r.get("lat")), "lng": fnum(r.get("lot")),
            "tel": clean(r.get("telno")),
            "area": fnum(r.get("area")),
            "cap": num(r.get("pscpCnt")), "now": num(r.get("nowNope")), "staff": num(r.get("tnoemp")),
            "oper": clean(r.get("operInstType")), "rep": clean(r.get("rprsvNm")),
            "ref": clean(r.get("dataCrtrYmd")),
        })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["name"]))
    CHILD_OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"지역아동센터 {len(out):,}곳 저장 → {CHILD_OUT}")
    return out


def build_teen(valid: set[str]) -> list[dict]:
    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    rows = fetch_std("tn_pubr_public_teen_training_fclt_api", session)
    out = []
    for r in rows:
        sido, sgg, slug = region_of(r.get("ctpvNm"), r.get("sggNm"), valid,
                                    clean(r.get("lctnRoadNm")) + " " + clean(r.get("lctnLotnoAddr")))
        out.append({
            "name": clean(r.get("fcltNm")),
            "sido": sido, "sigungu": sgg, "slug": slug,
            "addr": clean(r.get("lctnRoadNm")) or clean(r.get("lctnLotnoAddr")),
            "addr2": clean(r.get("lctnLotnoAddr")),
            "tel": clean(r.get("telno")),
            "org": clean(r.get("operGrpNm")), "orgTel": clean(r.get("operGrpTelno")),
            "main": clean(r.get("mainFclt")), "rep": clean(r.get("rprsvNm")),
            "plot": fnum(r.get("pltar")), "gfa": fnum(r.get("gfa")), "staff": num(r.get("tnoemp")),
            "ref": clean(r.get("dataCrtrYmd")),
        })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["name"]))
    TEEN_OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"청소년수련시설 {len(out):,}곳 저장 → {TEEN_OUT}")
    return out


def build_sports(valid: set[str]) -> list[dict]:
    """KSPO 전국체육시설 정보 — 전체 페이지를 받아 '정상운영' 시설만 남긴다."""
    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    PAGE_DIR = Path("data/raw/sports_pages")
    PAGE_DIR.mkdir(parents=True, exist_ok=True)

    def page(n: int):
        cache_f = PAGE_DIR / f"p{n}.json"
        if cache_f.exists():
            try:
                return json.loads(cache_f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        params = {"serviceKey": DATA_KEY, "pageNo": n, "numOfRows": 1000, "resultType": "json"}
        for attempt in range(4):
            try:
                r = session.get(SPORT_API, params=params, timeout=120)
                r.raise_for_status()
                body = r.json()["response"]["body"]
                its = (body.get("items") or {}).get("item") or []
                cache_f.write_text(json.dumps({"totalCount": body.get("totalCount"), "item": its}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                return {"totalCount": body.get("totalCount"), "item": its}
            except Exception:  # noqa: BLE001
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))

    first = page(1)
    total = int(first.get("totalCount") or 0)
    pages = (total + 999) // 1000
    print(f"전국체육시설: total {total:,} · {pages}페이지")

    out: list[dict] = []
    seen: set[str] = set()
    lock = threading.Lock()
    raw_all = [first.get("item") or []]

    def work(n):
        b = page(n)
        its = b.get("item") or []
        with lock:
            raw_all.append(its)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(work, range(2, pages + 1)))

    stats = {"total": total, "closed": 0, "normal": 0, "dup": 0, "unknown": 0}
    for its in raw_all:
        if isinstance(its, dict):
            its = [its]
        for r in its:
            stat = clean(r.get("faci_stat_nm"))
            stats["closed" if stat == "폐업" else ("normal" if stat == "정상운영" else "unknown")] += 1
            if stat != "정상운영":
                continue
            fid = clean(r.get("faci_cd"))
            if not fid or fid in seen:
                stats["dup"] += 1
                continue
            seen.add(fid)
            sido, sgg, slug = region_of(r.get("addr_ctpv_nm") or r.get("cp_nm"),
                                        r.get("addr_cpb_nm") or r.get("cpb_nm"), valid,
                                        clean(r.get("faci_road_addr")) or clean(r.get("faci_addr")))
            out.append({
                "id": fid,
                "name": clean(r.get("faci_nm")),
                "sido": sido, "sigungu": sgg, "slug": slug,
                "ftype": clean(r.get("ftype_nm")), "fcob": clean(r.get("fcob_nm")), "gb": clean(r.get("faci_gb_nm")),
                "addr": clean(r.get("faci_road_addr")) or clean(r.get("faci_addr")),
                "emd": clean(r.get("addr_emd_nm")),
                "lat": fnum(r.get("faci_lat")), "lng": fnum(r.get("faci_lot")),
                "zip": clean(r.get("faci_road_zip")) or clean(r.get("faci_zip")),
                "gfa": fnum(r.get("faci_gfa")),
                "base": clean(r.get("base_ymd")), "upd": clean(r.get("updt_dt")),
            })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["ftype"], x["name"]))
    SPORT_OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"체육시설 정상운영 {len(out):,}곳 저장 → {SPORT_OUT} (폐업 제외 {stats['closed']:,} · 중복 {stats['dup']:,} · 기타 {stats['unknown']:,})")
    stats["saved"] = len(out)
    return out


def main():
    if not DATA_KEY:
        print("DATA_GO_KR_KEY 환경변수가 없어 수집을 건너뜁니다.")
        sys.exit(0)
    valid = load_valid()
    only = os.environ.get("CARE_ONLY", "").strip()
    meta = {"fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    if only in ("", "library"):
        lib = build_library(valid)
        meta["library"] = len(lib)
    if only in ("", "care"):
        child = build_child(valid)
        teen = build_teen(valid)
        sport = build_sports(valid)
        meta.update({"child_centers": len(child), "teen_facilities": len(teen), "sports_facilities": len(sport)})
    META_OUT.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("완료:", meta)


if __name__ == "__main__":
    main()
