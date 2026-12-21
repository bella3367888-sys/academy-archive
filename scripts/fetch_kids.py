#!/usr/bin/env python3
"""유치원알리미 Open API — 전국 유치원 공시정보 수집기.

`https://e-childschoolinfo.moe.go.kr/api/notice/{ep}.do?key=…&sidoCode=…&sggCode=…`

  basicInfo2         유치원 기본현황(원명·설립유형·주소·전화·홈페이지·학급/정원/원아·좌표 등)
  schoolBus          통학차량 현황
  afterSchoolPresent 방과후 과정 편성·운영 현황
  teachersInfo       직위·자격별 교직원 현황
  schoolMeal         급식운영 현황

시도·시군구 코드표는 유치원알리미 `openApi/sidoSigunguCode.do` (xls) 에서 내려받아
`data/raw/kinder_sgg_codes.json` 으로 보관한다(없으면 자동 다운로드·파싱).

환경변수
  KINDER_API_KEY  유치원알리미 인증키 (볼트의 이름 있는 비밀값)
  KINDER_WORKERS  병렬 스레드 수 (기본 4)
  KINDER_MAX_SGG  이번 실행 최대 시군구 처리 수 (기본 0 = 제한 없음)
  KINDER_FRESH    1 이면 캐시 무시하고 다시 받음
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

BASE_URL = "https://e-childschoolinfo.moe.go.kr/api/notice/{ep}.do"
CODE_URL = "https://e-childschoolinfo.moe.go.kr/openApi/sidoSigunguCode.do"
CODES_JSON = Path("data/raw/kinder_sgg_codes.json")
COORDS_PATH = Path("data/region_coords.json")
OUT_PATH = Path("data/kinder.json")
META_PATH = Path("data/kinder_meta.json")
CACHE_PATH = Path("data/raw/kinder_cache.json")

KINDER_API_KEY = os.environ.get("KINDER_API_KEY", "").strip()
WORKERS = int(os.environ.get("KINDER_WORKERS", "4"))
MAX_SGG = int(os.environ.get("KINDER_MAX_SGG", "0"))
FRESH = os.environ.get("KINDER_FRESH") == "1"

ENDPOINTS = ["basicInfo2", "schoolBus", "afterSchoolPresent", "teachersInfo", "schoolMeal"]

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]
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


def ensure_codes() -> list[dict]:
    """시도·시군구 코드표(xls=HTML 테이블) 확보 → JSON."""
    if CODES_JSON.exists():
        return json.loads(CODES_JSON.read_text(encoding="utf-8"))
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0"})
    r = s.get(CODE_URL, timeout=60)
    r.raise_for_status()
    t = r.content.decode("utf-8", "ignore")
    rows = re.findall(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", t, re.S)
    out = []
    for sido, sc, sgg, code in rows:
        out.append({"sido": sido.strip(), "sido_code": sc.strip(), "sgg": sgg.strip(), "sgg_code": code.strip()})
    CODES_JSON.parent.mkdir(parents=True, exist_ok=True)
    CODES_JSON.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def region_of(code_row: dict, valid: set[str]) -> tuple[str, str, str]:
    """(사이트 시도명, 사이트 시군구명, 슬러그)."""
    sido_raw, sgg_raw = code_row["sido"], code_row["sgg"]
    if sido_raw.startswith("전남광주통합특별시"):
        if sgg_raw in GWANGJU_GU:
            sido = "광주광역시"
        else:
            sido = "전라남도"
    else:
        sido = sido_raw if sido_raw in SIDO_ORDER else ""
    cands = [sgg_raw, sgg_raw.split()[0] if " " in sgg_raw else sgg_raw]
    for c in cands:
        if sido and f"{sido}-{c}" in valid:
            return sido, c, f"{sido}-{c}"
    # 보정: 부분 일치
    if sido:
        for k in valid:
            if k.startswith(sido + "-"):
                g = k.split("-", 1)[1]
                if g in sgg_raw or sgg_raw in g:
                    return sido, g, k
    return sido, sgg_raw, f"{sido}-{sgg_raw}"


def api_get(ep: str, sido_code: str, sgg_code: str, session: requests.Session):
    params = {"key": KINDER_API_KEY, "sidoCode": sido_code, "sggCode": sgg_code}
    for attempt in range(4):
        try:
            r = session.get(BASE_URL.format(ep=ep), params=params, timeout=90)
            r.raise_for_status()
            data = r.json()
            break
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(1.2 * (attempt + 1))
    status = data.get("status")
    if status == "SUCCESS":
        return data.get("kinderInfo") or []
    msg = data.get("message", "")
    if status == "DENIED" and ("점검" in msg or "없" in msg):
        return []  # 항목 점검 중 → 빈 목록으로 처리
    raise RuntimeError(f"{ep} {sgg_code}: {status} {msg}")


def build_region(code_row: dict, session: requests.Session) -> dict:
    out = {}
    for ep in ENDPOINTS:
        out[ep] = api_get(ep, code_row["sido_code"], code_row["sgg_code"], session)
    return out


def main():
    if not KINDER_API_KEY:
        print("KINDER_API_KEY 환경변수가 없어 수집을 건너뜁니다.")
        sys.exit(0)
    codes = ensure_codes()
    valid = set(json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"].keys()) if COORDS_PATH.exists() else set()
    cache = {}
    if CACHE_PATH.exists() and not FRESH:
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}
    todo = [c for c in codes if c["sgg_code"] not in cache]
    if MAX_SGG:
        todo = todo[:MAX_SGG]
    print(f"유치원 공시정보 수집: 전체 {len(codes)}개 시군구 · 남은 {len(todo)}곳 · 스레드 {WORKERS}")

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    lock = threading.Lock()
    done = 0
    errors = 0
    started = time.time()

    def work(row: dict):
        nonlocal done, errors
        try:
            data = build_region(row, session)
        except Exception as e:  # noqa: BLE001
            with lock:
                errors += 1
                print("  실패", row["sgg_code"], row["sgg"], e)
            return
        with lock:
            cache[row["sgg_code"]] = data
            done += 1
            if done % 10 == 0:
                print(f"  {done}/{len(todo)} 시군구 완료 ({time.time() - started:.0f}초) · 유치원 {sum(len(v['basicInfo2']) for v in cache.values()):,}곳")
                CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=max(1, WORKERS)) as pool:
        list(pool.map(work, todo))

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---- 정규화 ----
    rows_out = []
    seen = set()
    reg_stats = {}
    for c in codes:
        data = cache.get(c["sgg_code"])
        if not data:
            continue
        sido, sgg, slug = region_of(c, valid)
        if slug not in reg_stats:
            reg_stats[slug] = {"slug": slug, "sido": sido, "sigungu": sgg, "sgg_code": c["sgg_code"], "n": 0}
        b = {r.get("kindercode"): r for r in data.get("basicInfo2", [])}
        bus = {r.get("kindercode"): r for r in data.get("schoolBus", [])}
        aft = {r.get("kindercode"): r for r in data.get("afterSchoolPresent", [])}
        tch = {r.get("kindercode"): r for r in data.get("teachersInfo", [])}
        meal = {r.get("kindercode"): r for r in data.get("schoolMeal", [])}
        for rid, r in b.items():
            if not rid or rid in seen:
                continue
            seen.add(rid)
            rec = {
                "id": rid,
                "name": clean(r.get("kindername")),
                "sido": sido, "sigungu": sgg, "slug": slug,
                "office": clean(r.get("officeedu")),
                "suboffice": clean(r.get("subofficeedu")),
                "est": clean(r.get("establish")),
                "edate": clean(r.get("edate")),
                "odate": clean(r.get("odate")),
                "addr": clean(r.get("addr")),
                "tel": clean(r.get("telno")),
                "fax": clean(r.get("faxno")),
                "home": clean(r.get("hpaddr")),
                "opertime": clean(r.get("opertime")),
                "cl": [num(r.get("clcnt3")), num(r.get("clcnt4")), num(r.get("clcnt5")), num(r.get("mixclcnt")), num(r.get("shclcnt"))],
                "pp": [num(r.get("ppcnt3")), num(r.get("ppcnt4")), num(r.get("ppcnt5")), num(r.get("mixppcnt")), num(r.get("shppcnt"))],
                "prm": num(r.get("prmstfcnt")),
                "rec": [num(r.get("ag3fpcnt")), num(r.get("ag4fpcnt")), num(r.get("ag5fpcnt")), num(r.get("mixfpcnt")), num(r.get("spcnfpcnt"))],
                "lat": fnum(r.get("lttdcdnt")),
                "lng": fnum(r.get("lngtcdnt")),
                "pbnt": clean(r.get("pbnttmng")),
                "rppn": clean(r.get("rppnname")),
            }
            bb = bus.get(rid) or {}
            rec["bus"] = {"y": clean(bb.get("vhcl_oprn_yn")), "op": num(bb.get("opra_vhcnt")), "dc": num(bb.get("dclr_vhcnt"))}
            aa = aft.get(rid) or {}
            rec["aft"] = {"in": num(aa.get("inor_clcnt")), "pm": num(aa.get("pm_rrgn_clcnt")), "ip": num(aa.get("inor_ptcn_kpcnt")),
                          "pp": num(aa.get("pm_rrgn_ptcn_kpcnt")), "t": clean(aa.get("oper_time"))}
            tt = tch.get(rid) or {}
            rec["tch"] = {"all": num(tt.get("owcnt")), "gn": num(tt.get("gnrl_thcnt")), "sp": num(tt.get("spcn_thcnt"))}
            mm = meal.get(rid) or {}
            rec["meal"] = {"way": clean(mm.get("mlsr_oprn_way_tp_cd")), "k": num(mm.get("mlsr_kpcnt")), "c": num(mm.get("cmcnt")), "ms": clean(mm.get("mas_mspl_dclr_yn"))}
            rows_out.append(rec)
            reg_stats[slug]["n"] += 1

    rows_out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["name"], x["id"]))
    OUT_PATH.write_text(json.dumps(rows_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(rows_out),
        "sgg_collected": len([c for c in codes if c["sgg_code"] in cache]),
        "sgg_total": len(codes),
        "errors": errors,
        "regions": sorted(reg_stats.values(), key=lambda x: (-x["n"], x["slug"])),
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 전국 유치원 {len(rows_out):,}곳 · 시군구 {len(reg_stats)} / {len(codes)} · 오류 {errors}")


if __name__ == "__main__":
    main()
