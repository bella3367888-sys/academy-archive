#!/usr/bin/env python3
"""나이스(NEIS) 학원·교습소 현황 전수 수집기.

`https://open.neis.go.kr/hub/acaInsTiInfo` 에서 전국 17개 시·도교육청의
학원·교습소·체육시설 전체를 페이지 제한 없이 `pSize=1000` 으로 끝까지
받아 정규화한 뒤 `data/neis_academies.json` 에 저장한다.

환경변수
  NEIS_API_KEY   나이스 교육정보 개방 포털 인증키 (볼트의 이름 있는 비밀값)
  EDU_OFFICES    수집할 교육청 코드 목록(쉼표 구분, 기본: 전국 17개)
  P_SIZE         페이지당 건수 (기본 1000, 나이스 최대치)
  MAX_PAGES      교육청당 최대 페이지 수 (기본 0 = 제한 없음)
  WORKERS        교육청 병렬 수집 스레드 수 (기본 5)

기존 `data/academies.json`(샘플 7곳)은 건드리지 않고, 원본 성격의
`data/neis_academies.json` 만 새로 쓴다. 실제 사이트용 병합 데이터는
`scripts/build_dataset.py` 가 만든다.
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import requests

API_URL = "https://open.neis.go.kr/hub/acaInsTiInfo"
OUT_PATH = Path("data/neis_academies.json")
META_PATH = Path("data/neis_meta.json")

# 시·도교육청 코드 → (표시용 시·도명, 교육청명)
OFFICES = {
    "B10": ("서울특별시", "서울특별시교육청"),
    "C10": ("부산광역시", "부산광역시교육청"),
    "D10": ("대구광역시", "대구광역시교육청"),
    "E10": ("인천광역시", "인천광역시교육청"),
    "F10": ("광주광역시", "광주광역시교육청"),
    "G10": ("대전광역시", "대전광역시교육청"),
    "H10": ("울산광역시", "울산광역시교육청"),
    "I10": ("세종특별자치시", "세종특별자치시교육청"),
    "J10": ("경기도", "경기도교육청"),
    "K10": ("강원특별자치도", "강원특별자치도교육청"),
    "M10": ("충청북도", "충청북도교육청"),
    "N10": ("충청남도", "충청남도교육청"),
    "P10": ("전북특별자치도", "전북특별자치도교육청"),
    "Q10": ("전라남도", "전라남도교육청"),
    "R10": ("경상북도", "경상북도교육청"),
    "S10": ("경상남도", "경상남도교육청"),
    "T10": ("제주특별자치도", "제주특별자치도교육청"),
}

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
P_SIZE = int(os.environ.get("P_SIZE", "1000"))
MAX_PAGES = int(os.environ.get("MAX_PAGES", "0"))  # 0 = 제한 없음
WORKERS = int(os.environ.get("WORKERS", "5"))


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def fetch_page(office_code: str, page: int, session: requests.Session) -> tuple[list[dict], int]:
    """한 페이지를 받아 (행 목록, 전체 건수) 를 돌려준다. 실패 시 재시도."""
    params = {
        "KEY": NEIS_API_KEY,
        "Type": "json",
        "pIndex": page,
        "pSize": P_SIZE,
        "ATPT_OFCDC_SC_CODE": office_code,
    }
    last_err = None
    for attempt in range(4):
        try:
            resp = session.get(API_URL, params=params, timeout=120)
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("acaInsTiInfo")
            if not blocks or len(blocks) < 2:
                # INFO-200 (데이터 없음) 또는 오류 응답
                res = blocks[0].get("RESULT") if blocks else None
                if res and res.get("CODE") == "INFO-200":
                    return [], 0
                raise RuntimeError(f"unexpected response: {str(data)[:200]}")
            head = blocks[0].get("head", [])
            total = 0
            for h in head:
                if "list_total_count" in h:
                    total = int(h["list_total_count"])
            return blocks[1].get("row", []), total
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"[{office_code} p{page}] 실패: {last_err}")


def normalize_row(row: dict, office_code: str) -> dict | None:
    aca_id = clean(row.get("ACA_ASNUM"))
    name = clean(row.get("ACA_NM"))
    if not aca_id or not name:
        return None
    sido, _ = OFFICES.get(office_code, (clean(row.get("ATPT_OFCDC_SC_NM")), ""))
    sigungu = clean(row.get("ADMST_ZONE_NM"))
    addr = " ".join(x for x in (clean(row.get("FA_RDNMA")), clean(row.get("FA_RDNDA"))) if x).strip()
    try:
        cap = int(row.get("TOFOR_SMTOT") or 0)
    except (TypeError, ValueError):
        cap = 0
    return {
        # ACA_ASNUM('학원지정번호')은 교육청 안에서만 유일하므로 교육청 코드와 묶어 전역 ID로 쓴다.
        "id": f"{office_code}-{aca_id}",
        "asnum": aca_id,
        "office_code": office_code,
        "name": name,
        "inst": clean(row.get("ACA_INSTI_SC_NM")) or "학원",
        "sido": sido,
        "sigungu": sigungu,
        "office": clean(row.get("ATPT_OFCDC_SC_NM")),
        "realm": clean(row.get("REALM_SC_NM")),
        "ord": clean(row.get("LE_ORD_NM")),
        "course": clean(row.get("LE_CRSE_NM")) or clean(row.get("LE_CRSE_LIST_NM")),
        "tuition_raw": clean(row.get("PSNBY_THCC_CNTNT")),
        "disclose": clean(row.get("THCC_OTHBC_YN")),
        "capacity": cap,
        "addr": addr,
        "zip": clean(row.get("FA_RDNZC")),
        "phone": clean(row.get("FA_TELNO")),
        "status": clean(row.get("REG_STTUS_NM")),
        "load": clean(row.get("LOAD_DTM")),
    }


def fetch_office(office_code: str) -> dict:
    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    rows_all: list[dict] = []
    total = None
    page = 1
    seen_ids: set[str] = set()
    while True:
        if MAX_PAGES and page > MAX_PAGES:
            break
        rows, t = fetch_page(office_code, page, session)
        if total is None:
            total = t
        if not rows:
            break
        for r in rows:
            item = normalize_row(r, office_code)
            if item and item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                rows_all.append(item)
        if total and len(rows_all) >= total:
            break
        if len(rows) < P_SIZE:
            break
        page += 1
        time.sleep(0.05)
    return {"code": office_code, "total": total or 0, "collected": len(rows_all), "rows": rows_all, "pages": page}


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다. (기존 데이터 유지)")
        sys.exit(0)

    codes = [c.strip() for c in os.environ.get("EDU_OFFICES", ",".join(OFFICES)).split(",") if c.strip()]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    all_rows: dict[str, dict] = {}
    meta = {}

    with ThreadPoolExecutor(max_workers=max(1, min(WORKERS, len(codes)))) as pool:
        futs = {pool.submit(fetch_office, c): c for c in codes}
        for fut in as_completed(futs):
            code = futs[fut]
            try:
                res = fut.result()
            except Exception as e:  # noqa: BLE001
                print(f"[{code}] 수집 실패: {e}")
                continue
            for r in res["rows"]:
                all_rows[r["id"]] = r
            meta[code] = {
                "sido": OFFICES.get(code, ("", ""))[0],
                "total": res["total"],
                "collected": res["collected"],
                "pages": res["pages"],
            }
            print(f"[{code}] {OFFICES.get(code, ('', code))[0]} {res['collected']:,}/{res['total']:,}건 ({res['pages']}페이지)")

    result = sorted(all_rows.values(), key=lambda x: (x["sido"], x["sigungu"], x["name"], x["id"]))
    OUT_PATH.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    META_PATH.write_text(
        json.dumps(
            {
                "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "total": len(result),
                "offices": meta,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"저장 완료: {OUT_PATH} (총 {len(result):,}건, {time.time() - started:.1f}초)")


if __name__ == "__main__":
    main()
