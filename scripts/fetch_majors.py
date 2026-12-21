#!/usr/bin/env python3
"""나이스(NEIS) 학과정보 수집기 — `open.neis.go.kr/hub/schoolMajorinfo`.

학교별 계열(일반계·공업계·과학계…)과 학과·과정(일반학과·스마트기계과·자연과정…)을
수집해 `data/neis_majors.json` 에 저장한다.

schoolMajorinfo 는 시·도교육청 코드(ATPT_OFCDC_SC_CODE)만으로 교육청 전체를
페이지 단위(pSize=1000)로 내려받을 수 있다. 그래서 학교별 호출 없이 교육청 17곳
(20여 회 호출)만으로 전국 고교·학과 정보를 모두 받는다. 응답의 SD_SCHUL_CODE 가
비어 있어, 같은 교육청 안의 학교명(SCHUL_NM)으로 `data/neis_schools.json` 의
학교 id 와 연결한다.

환경변수
  NEIS_API_KEY   나이스 인증키
  MAJORS_FRESH   1 이면 캐시 무시하고 다시 받음
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

API_URL = "https://open.neis.go.kr/hub/schoolMajorinfo"
SCHOOLS_PATH = Path("data/neis_schools.json")
OUT_PATH = Path("data/neis_majors.json")
META_PATH = Path("data/majors_meta.json")
CACHE_PATH = Path("data/raw/majors_cache.json")

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
FRESH = os.environ.get("MAJORS_FRESH") == "1"
P_SIZE = 1000

OFFICE_ORDER = ["B10", "C10", "D10", "E10", "F10", "G10", "H10", "I10", "J10", "K10",
                "M10", "N10", "P10", "Q10", "R10", "S10", "T10"]


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def fetch_office(office_code: str, session: requests.Session):
    """교육청 전체 학과정보를 페이지별로 받아 (행 목록, 상태) 반환."""
    rows: list[dict] = []
    page = 1
    total = None
    while True:
        params = {"KEY": NEIS_API_KEY, "Type": "json", "pIndex": page, "pSize": P_SIZE,
                  "ATPT_OFCDC_SC_CODE": office_code}
        data = None
        for attempt in range(4):
            try:
                resp = session.get(API_URL, params=params, timeout=90)
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception:  # noqa: BLE001
                if attempt == 3:
                    raise
                time.sleep(1.2 * (attempt + 1))
        if "schoolMajorinfo" not in data:
            res = data.get("RESULT") or {}
            code = res.get("CODE", "")
            if code == "INFO-200":
                return rows, "ok"
            if code == "ERROR-337":
                return None, "limit"
            return None, f"err:{code}:{res.get('MESSAGE', '')}"
        blocks = data["schoolMajorinfo"]
        if total is None:
            for h in blocks[0].get("head", []):
                if "list_total_count" in h:
                    total = int(h["list_total_count"])
        page_rows = blocks[1].get("row", []) if len(blocks) > 1 else []
        rows.extend(page_rows)
        if not page_rows or (total is not None and len(rows) >= total) or len(page_rows) < P_SIZE:
            break
        page += 1
        time.sleep(0.05)
    return rows, "ok"


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다. (기존 데이터 유지)")
        sys.exit(0)
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    by_office_name: dict[tuple[str, str], str] = {}
    for s in schools:
        if s.get("office_code") and s.get("code"):
            by_office_name[(s["office_code"], clean(s.get("name", "")))] = s["id"]
    offices = [o for o in OFFICE_ORDER if any(k[0] == o for k in by_office_name)]
    for o in sorted({k[0] for k in by_office_name}):
        if o not in offices:
            offices.append(o)

    cache = {"offices": {}}
    if CACHE_PATH.exists() and not FRESH:
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {"offices": {}}
    done_offices: dict[str, list] = cache.get("offices", {})

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    todo = [o for o in offices if o not in done_offices]
    print(f"학과정보 수집: 교육청 {len(offices)}곳 중 남은 {len(todo)}곳")
    calls = 0
    limit_hit = False
    errors = 0
    for o in todo:
        try:
            rows, status = fetch_office(o, session)
        except Exception as e:  # noqa: BLE001
            errors += 1
            print("  실패", o, e)
            continue
        if status == "limit":
            limit_hit = True
            print("일별 호출 한도(ERROR-337)에 도달 — 여기까지 저장합니다.")
            break
        if status != "ok":
            errors += 1
            print("  응답 이상", o, status)
            continue
        done_offices[o] = rows
        calls += 1

    # 학교 id 로 정리 — 같은 학교의 주간/야간·계열·학과를 중복 없이 [[계열, 학과], ...]
    # 응답 행의 ATPT_OFCDC_SC_CODE + SD_SCHUL_CODE 가 학교 id 와 같다(교육청 조회라도
    # 각 행에 학교의 실제 교육청·학교코드가 채워져 내려온다). 비어 있을 때만 이름으로 찾는다.
    school_ids = {s["id"] for s in schools}
    majors: dict[str, list[list[str]]] = {}
    unmatched = 0
    for o, rows in done_offices.items():
        for r in rows:
            oc = clean(r.get("ATPT_OFCDC_SC_CODE")) or o
            sc = clean(r.get("SD_SCHUL_CODE"))
            sid = f"{oc}-{sc}" if sc and f"{oc}-{sc}" in school_ids else ""
            if not sid:
                sid = by_office_name.get((oc, clean(r.get("SCHUL_NM")))) or by_office_name.get((o, clean(r.get("SCHUL_NM"))))
            if not sid:
                unmatched += 1
                continue
            ord_nm = clean(r.get("ORD_SC_NM"))
            dept = clean(r.get("DDDEP_NM"))
            if not ord_nm and not dept:
                continue
            pair = [ord_nm, dept]
            arr = majors.setdefault(sid, [])
            if pair not in arr:
                arr.append(pair)

    cache = {"offices": done_offices}
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    OUT_PATH.write_text(json.dumps({
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "schools": majors,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "offices_total": len(offices),
        "offices_done": len(done_offices),
        "schools_with_majors": len(majors),
        "rows_unmatched": unmatched,
        "calls_this_run": calls,
        "limit_hit": limit_hit,
        "errors": errors,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 학과 있는 학교 {len(majors):,}곳 · 교육청 {len(done_offices)}/{len(offices)} · 미매칭 행 {unmatched}"
          + (" · 한도 도달" if limit_hit else ""))


if __name__ == "__main__":
    main()
