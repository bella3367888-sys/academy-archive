#!/usr/bin/env python3
"""나이스(NEIS) 학교기본정보 전수 수집기.

`https://open.neis.go.kr/hub/schoolInfo` 에서 전국 초·중·고·특수·각종학교
기본정보(학교명·종류·시도·시군구·주소·전화·홈페이지·남녀공학·설립구분·
고교유형·개교일 등)를 `pSize=1000` 으로 끝까지 받아 정규화한 뒤
`data/neis_schools.json` 에 저장한다.

환경변수
  NEIS_API_KEY   나이스 교육정보 개방 포털 인증키 (볼트의 이름 있는 비밀값)
  P_SIZE         페이지당 건수 (기본 1000, 나이스 최대치)
  MAX_CALLS      이번 실행에서 쓸 최대 호출 수 (기본 60)
"""
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

API_URL = "https://open.neis.go.kr/hub/schoolInfo"
OUT_PATH = Path("data/neis_schools.json")
META_PATH = Path("data/schools_meta.json")
COORDS_PATH = Path("data/region_coords.json")

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
P_SIZE = int(os.environ.get("P_SIZE", "1000"))
MAX_CALLS = int(os.environ.get("MAX_CALLS", "60"))

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]
# 나이스 LCTN_SC_NM → 사이트 시·도명 (2026년 교육청 통합 명칭 반영)
LCTN_MAP = {
    "전남광주통합특별시(전남)": "전라남도",
    "전남광주통합특별시(광주)": "광주광역시",
    "전남광주통합특별시": "전라남도",
}
ADDR_SIDO_FIX = {
    "전남광주통합특별시": None,  # LCTN_SC_NM 으로 결정
}


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def load_regions() -> dict[str, str]:
    """'시도-시군구' → 시군구 (region_coords.json 기준)."""
    if not COORDS_PATH.exists():
        return {}
    return set(json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"].keys())


def split_region(lctn: str, addr: str, ju_org: str, valid: set[str]) -> tuple[str, str]:
    """나이스 위치명(LCTN_SC_NM)+주소에서 시·도·시군구를 뽑는다.
    주소가 시도명으로 시작하지 않는 경우가 있어(예: '(본교) …', '전북특별자치도교육청전주시 …')
    같은 시도 안의 시군구 이름을 주소·교육지원청명에서 찾아 매칭한다."""
    sido = LCTN_MAP.get(lctn, lctn if lctn in SIDO_ORDER else "")
    if not sido:
        return "", ""
    if sido == "세종특별자치시":
        return sido, "세종특별자치시"
    sg_list = sorted((k.split("-", 1)[1] for k in valid if k.startswith(sido + "-")), key=len, reverse=True)
    text = (addr or "") + " " + (ju_org or "")
    for sg in sg_list:
        if sg in text:
            return sido, sg
    # 교육지원청 이름에서 시군구 추정 (예: '충청남도홍성교육지원청' → 홍성군)
    m = re.search(r"([가-힣]+?)교육지원청", ju_org or "")
    if m:
        tok = re.sub(r"^.*?(?:특별시|광역시|특별자치시|특별자치도|도)", "", m.group(1))
        for sg in sg_list:
            if tok and (sg.startswith(tok[:2]) or tok.startswith(sg[:2])):
                return sido, sg
    return sido, ""


def renormalize() -> None:
    """API 호출 없이 저장된 neis_schools.json의 시군구 매칭만 다시 계산한다."""
    valid = load_regions()
    rows = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    for x in rows:
        x["sido"], x["sigungu"] = split_region(x.get("lctn", ""), x.get("addr", ""), x.get("ju_org", ""), valid)
    rows.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["name"], x["id"]))
    OUT_PATH.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    from collections import Counter
    bad = Counter((x["sido"], x["sigungu"], x["addr"][:30]) for x in rows if x["sido"] and f"{x['sido']}-{x['sigungu']}" not in valid)
    print("시군구 미매칭:", len(bad), bad.most_common(10))
    print("매칭:", sum(1 for x in rows if f"{x['sido']}-{x['sigungu']}" in valid), "/", len(rows))


def normalize_row(row: dict, valid: set[str]) -> dict | None:
    code = clean(row.get("SD_SCHUL_CODE"))
    name = clean(row.get("SCHUL_NM"))
    if not code or not name:
        return None
    office_code = clean(row.get("ATPT_OFCDC_SC_CODE"))
    lctn = clean(row.get("LCTN_SC_NM"))
    addr_road = clean(row.get("ORG_RDNMA"))
    addr_detail = clean(row.get("ORG_RDNDA"))
    ju_org = clean(row.get("JU_ORG_NM"))
    sido, sigungu = split_region(lctn, addr_road, ju_org, valid)
    hmpg = clean(row.get("HMPG_ADRES"))
    if hmpg and not re.match(r"^https?://", hmpg):
        hmpg = "http://" + hmpg
    return {
        "id": f"{office_code}-{code}",
        "office_code": office_code,
        "office": clean(row.get("ATPT_OFCDC_SC_NM")),
        "code": code,
        "name": name,
        "eng": clean(row.get("ENG_SCHUL_NM")),
        "kind": clean(row.get("SCHUL_KND_SC_NM")),
        "lctn": lctn,
        "sido": sido,
        "sigungu": sigungu,
        "ju_org": clean(row.get("JU_ORG_NM")),
        "fond": clean(row.get("FOND_SC_NM")),
        "zip": clean(row.get("ORG_RDNZC")),
        "addr": (addr_road + (" " + addr_detail if addr_detail else "")).strip(),
        "tel": clean(row.get("ORG_TELNO")),
        "fax": clean(row.get("ORG_FAXNO")),
        "homepage": hmpg,
        "coedu": clean(row.get("COEDU_SC_NM")),
        "hs_type": clean(row.get("HS_SC_NM")) or clean(row.get("HS_GNRL_BUSNS_SC_NM")),
        "hs_order": clean(row.get("SPCLY_PURPS_HS_ORD_NM")),
        "special_ed": clean(row.get("INDST_SPECL_CCCCL_EXST_YN")),
        "day_night": clean(row.get("DGHT_SC_NM")),
        "entrust": clean(row.get("ENE_BFE_SEHF_SC_NM")),
        "fond_ymd": clean(row.get("FOND_YMD")),
        "anniv": clean(row.get("FOAS_MEMRD")),
        "load": clean(row.get("LOAD_DTM")),
    }


def main():
    if os.environ.get("RENORMALIZE") == "1" and OUT_PATH.exists():
        renormalize()
        return
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다. (기존 데이터 유지)")
        sys.exit(0)
    valid = load_regions()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})

    rows_all: list[dict] = []
    seen: set[str] = set()
    total = None
    page = 1
    calls = 0
    limit_hit = False
    while calls < MAX_CALLS:
        params = {"KEY": NEIS_API_KEY, "Type": "json", "pIndex": page, "pSize": P_SIZE}
        calls += 1
        try:
            data = session.get(API_URL, params=params, timeout=120).json()
        except Exception as e:  # noqa: BLE001
            print(f"[page {page}] 요청 실패: {e}")
            time.sleep(2)
            calls -= 1
            continue
        if "schoolInfo" not in data:
            res = (data.get("RESULT") or {})
            if res.get("CODE") == "ERROR-337":
                limit_hit = True
                print("일별 호출 한도(ERROR-337)에 도달했습니다.")
            elif res.get("CODE") == "INFO-200":
                pass
            else:
                print("예상치 못한 응답:", str(data)[:200])
            break
        blocks = data["schoolInfo"]
        if total is None:
            for h in blocks[0].get("head", []):
                if "list_total_count" in h:
                    total = int(h["list_total_count"])
        rows = blocks[1].get("row", []) if len(blocks) > 1 else []
        if not rows:
            break
        for r in rows:
            item = normalize_row(r, valid)
            if item and item["id"] not in seen:
                seen.add(item["id"])
                rows_all.append(item)
        print(f"[page {page}] {len(rows)}건 수집 (누적 {len(rows_all):,}/{total or 0:,})")
        if total and len(rows_all) >= total:
            break
        if len(rows) < P_SIZE:
            break
        page += 1
        time.sleep(0.05)

    rows_all.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["name"], x["id"]))
    OUT_PATH.write_text(json.dumps(rows_all, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(rows_all),
        "api_total": total or 0,
        "calls": calls,
        "limit_hit": limit_hit,
        "domestic": sum(1 for x in rows_all if x["sido"]),
        "overseas": sum(1 for x in rows_all if not x["sido"]),
        "unmatched_region": sum(1 for x in rows_all if x["sido"] and not x["sigungu"]),
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} (총 {len(rows_all):,}건, 호출 {calls}회, {time.time() - started:.1f}초)")

    # 진단: 시도·시군구 매칭 현황
    from collections import Counter
    bad = Counter((x["sido"], x["sigungu"]) for x in rows_all if x["sido"] and (not x["sigungu"] or f"{x['sido']}-{x['sigungu']}" not in valid))
    if bad:
        print("시군구 미매칭:", bad.most_common(15))
    print("시도별:", Counter(x["sido"] or "(재외)" for x in rows_all).most_common(20))


if __name__ == "__main__":
    main()
