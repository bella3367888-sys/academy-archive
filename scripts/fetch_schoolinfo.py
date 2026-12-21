#!/usr/bin/env python3
"""학교알리미 OpenAPI 수집기 — `https://www.schoolinfo.go.kr/openApi.do`.

학교알리미(한국교육학술정보원) 정형 공시정보를 시·군·구 단위로 받아
`data/schoolinfo.json` 에 학교(나이스 학교 id)별로 압축 저장한다.

  apiType 0   학교기본정보(공시 학교코드·좌표·홈페이지 등) · school 학급·학생·교원 조회의 키
  apiType 09  학년별·학급별 학생수(학급수·학급당 학생수·교사수·수업교원 1인당 학생수)
  apiType 22  직위별 교원 현황(교장·교감·보직·일반·특수·보건·영양·사서·기간제·강사…)
  apiType 56  동아리 활동 현황(창의적체험 동아리·학생자율동아리)
  apiType 59  방과후학교 운영 현황(프로그램·수강학생·초등돌봄교실)
  apiType 34  급식 실시 현황(운영방식·급식학생·급식비율·영양사·조리사·조리원·배식장소)
  apiType 08  수업일수 및 수업시수 현황
  apiType 63  성별 학생수

중요: 신규 발급 인증키는 **시·도(sidoCode)·시·군·구(sggCode) 입력이 필수**다.
  - 우리 사이트의 235개 시·군·구(slug) 를 학교알리미 시도/시군구 코드로 옮긴다
    (`data/schoolinfo_regions.json`, 시가 여러 구로 나뉜 곳은 구 코드를 모두 합쳐 조회).
  - 시·군·구 × 학교급(02 초등·03 중학·04 고등·05 특수·06 그외·07 각종) 단위로
    apiType 0 을 먼저 받아 학교 목록(SCHUL_CODE)을 얻고, 학교가 있는 (시군구, 학교급)만
    나머지 apiType 을 조회한다.
  - 전남·광주 27개 시·군·구를 먼저 받고 이어서 전국을 받는다(캐시로 이어 받기).

환경변수
  SCHOOLINFO_API_KEY   학교알리미 OpenAPI 인증키
  SI_SCOPE             priority(전남·광주만) | nation(기본: 전국)
  SI_YEAR              공시연도 pbanYr (기본 2026)
  SI_MAX_PAIRS         이번 실행 최대 (시군구) 처리 수 (기본 0 = 제한 없음)
  SI_WORKERS           병렬 스레드 수 (기본 6)
  SI_FRESH             1 이면 캐시 무시하고 다시 받음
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

API_URL = "https://www.schoolinfo.go.kr/openApi.do"
REGIONS_URL = "https://raw.githubusercontent.com/chrisryugj/schoolinfo-mcp/main/src/regions.json"

SCHOOLS_PATH = Path("data/neis_schools.json")
COORDS_PATH = Path("data/region_coords.json")
SI_REGIONS_PATH = Path("data/schoolinfo_regions.json")
OUT_PATH = Path("data/schoolinfo.json")
META_PATH = Path("data/schoolinfo_meta.json")
CACHE_PATH = Path("data/raw/schoolinfo_cache.json")

API_KEY = os.environ.get("SCHOOLINFO_API_KEY", "").strip()
SCOPE = os.environ.get("SI_SCOPE", "nation").strip()
YEAR = os.environ.get("SI_YEAR", "2026").strip()
MAX_PAIRS = int(os.environ.get("SI_MAX_PAIRS", "0"))
WORKERS = int(os.environ.get("SI_WORKERS", "6"))
FRESH = os.environ.get("SI_FRESH") == "1"

KIND_CODES = ["02", "03", "04", "05", "06", "07"]  # 초·중·고·특수·그외·각종
DETAIL_TYPES = ["09", "22", "56", "59", "34", "08", "63"]

# 시도명이 바뀐 곳 등 학교알리미 regions.json 에 그대로 없는 매핑
SLUG_OVERRIDES = {
    "대구광역시-군위군": [("47", "27720")],
}
PRIORITY_SIDOS = ("전라남도", "광주광역시")


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def num(v):
    if v is None or v == "":
        return None
    try:
        f = float(str(v).strip())
        return int(f) if f.is_integer() else f
    except ValueError:
        return None


def load_si_regions() -> dict:
    if SI_REGIONS_PATH.exists():
        return json.loads(SI_REGIONS_PATH.read_text(encoding="utf-8"))
    r = requests.get(REGIONS_URL, timeout=60)
    r.raise_for_status()
    data = r.json()
    SI_REGIONS_PATH.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return data


def region_pairs(slug: str, si_regions: dict) -> list[tuple[str, str]]:
    """우리 지역 slug → 학교알리미 (시도코드, 시군구코드) 목록."""
    sido, sigungu = slug.split("-", 1)
    out: list[tuple[str, str]] = []
    if sido in si_regions:
        v = si_regions[sido]
        if sigungu in v["sgg"]:
            out.append((v["code"], v["sgg"][sigungu]))
        for nm, cd in v["sgg"].items():
            if nm.startswith(sigungu + " "):  # '수원시 장안구' 등 시 산하 구
                out.append((v["code"], cd))
    for pair in SLUG_OVERRIDES.get(slug, []):
        if pair not in out:
            out.append(pair)
    return out


def call_api(session: requests.Session, api_type: str, sido: str, sgg: str, kind: str):
    params = {"apiKey": API_KEY, "apiType": api_type, "sidoCode": sido, "sggCode": sgg,
              "schulKndCode": kind, "pbanYr": YEAR}
    last_err = None
    for attempt in range(4):
        try:
            resp = session.get(API_URL, params=params, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            if data.get("resultCode") == "success":
                return data.get("list") or [], "ok"
            msg = clean(data.get("resultMsg"))
            return [], f"fail:{msg}"
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.0 * (attempt + 1))
    return None, f"err:{last_err}"


def main():
    if not API_KEY:
        print("SCHOOLINFO_API_KEY 환경변수가 없어 수집을 건너뜁니다. (기존 데이터 유지)")
        sys.exit(0)
    si_regions = load_si_regions()
    coords = json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"]
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    neis_slugs = {f"{s['sido']}-{s['sigungu']}" for s in schools if s.get("sido") and s.get("sigungu")}
    slugs = [sl for sl in coords if sl in neis_slugs]
    if SCOPE == "priority":
        slugs = [sl for sl in slugs if sl.split("-", 1)[0] in PRIORITY_SIDOS]
    # 지역 → (시군구코드) 목록, 쌍 → slug 역매핑
    pair_list: list[tuple[str, str, str]] = []  # (sido, sgg, slug)
    seen_pairs = set()
    for sl in slugs:
        for sido, sgg in region_pairs(sl, si_regions):
            if (sido, sgg) not in seen_pairs:
                seen_pairs.add((sido, sgg))
                pair_list.append((sido, sgg, sl))

    cache: dict = {"year": YEAR, "base": {}, "types": {t: {} for t in DETAIL_TYPES}, "fail": {}}
    if CACHE_PATH.exists() and not FRESH:
        try:
            old = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if old.get("year") == YEAR:
                cache = old
                for t in DETAIL_TYPES:
                    cache["types"].setdefault(t, {})
        except Exception:  # noqa: BLE001
            pass
    base: dict[str, list] = cache["base"]
    types: dict[str, dict[str, list]] = cache["types"]

    # 완료된 쌍 = 그 쌍의 6개 학교급 base 가 모두 캐시에 있음
    def pair_done(sido, sgg):
        return all(f"{sido}|{sgg}|{k}" in base for k in KIND_CODES)

    todo = [p for p in pair_list if not pair_done(p[0], p[1])]
    if MAX_PAIRS:
        todo = todo[:MAX_PAIRS]
    print(f"학교알리미 수집({SCOPE}, pbanYr={YEAR}): 시군구 쌍 {len(pair_list)}개 중 남은 {len(todo)}개 · 스레드 {WORKERS}")

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    lock = threading.Lock()
    stats = {"calls": 0, "ok": 0, "fail": 0, "errors": 0}
    fail_msgs: dict[str, int] = {}
    started = time.time()

    def do_pair(item):
        sido, sgg, slug = item
        local_calls = 0
        for kind in KIND_CODES:
            bkey = f"{sido}|{sgg}|{kind}"
            if bkey in base:
                rows = base[bkey]
            else:
                rows, status = call_api(session, "0", sido, sgg, kind)
                local_calls += 1
                if rows is None:
                    with lock:
                        stats["errors"] += 1
                    return
                with lock:
                    base[bkey] = rows
                if status != "ok":
                    with lock:
                        fail_msgs[status] = fail_msgs.get(status, 0) + 1
                if not rows:
                    continue
                time.sleep(0.02)
            if not rows:
                continue
            codes = {str(r.get("SCHUL_CODE") or "") for r in rows if r.get("SCHUL_CODE")}
            for t in DETAIL_TYPES:
                tkey = f"{sido}|{sgg}|{kind}"
                if tkey in types.get(t, {}):
                    continue
                drows, status = call_api(session, t, sido, sgg, kind)
                local_calls += 1
                if drows is None:
                    with lock:
                        stats["errors"] += 1
                    return
                # 학교가 실제 있는 행만 남긴다
                drows = [r for r in drows if str(r.get("SCHUL_CODE") or "") in codes or not r.get("SCHUL_CODE")]
                with lock:
                    types[t][tkey] = drows
                if status != "ok":
                    with lock:
                        fail_msgs[status] = fail_msgs.get(status, 0) + 1
                time.sleep(0.02)
        with lock:
            stats["calls"] += local_calls
            stats["ok"] += 1
            if stats["ok"] % 10 == 0:
                save_cache()
                print(f"  시군구 {stats['ok']}/{len(todo)} 완료 ({stats['calls']}호출, {time.time() - started:.0f}초)")

    def save_cache():
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps({"year": YEAR, "base": base, "types": types, "fail": fail_msgs},
                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=max(1, WORKERS)) as pool:
        for _ in pool.map(do_pair, todo):
            pass
    save_cache()
    print(f"수집 종료: 시군구 {stats['ok']}/{len(todo)} · 호출 {stats['calls']}회 · {time.time() - started:.0f}초 · 실패메시지 {fail_msgs}")
    strip_schoolinfo()


# ---------------------------------------------------------------------------
# 압축 저장: 학교 id(나이스) → 공시정보 레코드
# ---------------------------------------------------------------------------
def _first(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    for r in rows:
        if clean(r.get("DGHT_CRSE_SC_CODE")) in ("주간", ""):
            return r
    return rows[0]


def strip_schoolinfo():
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    si_regions = load_si_regions()
    coords = json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"]
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    neis_slugs = {f"{s['sido']}-{s['sigungu']}" for s in schools if s.get("sido") and s.get("sigungu")}

    # slug 별 이름 → 나이스 id
    by_slug_name: dict[str, dict[str, list[dict]]] = {}
    for s in schools:
        sl = f"{s.get('sido', '')}-{s.get('sigungu', '')}"
        if sl not in neis_slugs:
            continue
        key = re.sub(r"\s+", "", s["name"])
        by_slug_name.setdefault(sl, {}).setdefault(key, []).append(s)

    pair_to_slug = {}
    for sl in coords:
        if sl not in neis_slugs:
            continue
        for pair in region_pairs(sl, si_regions):
            pair_to_slug.setdefault(pair, sl)

    # 상세 apiType 행을 SCHUL_CODE 로 모은다
    detail: dict[str, dict[str, list[dict]]] = {}
    for t, keys in cache["types"].items():
        for key, rows in keys.items():
            for r in rows or []:
                sc = str(r.get("SCHUL_CODE") or "")
                if not sc:
                    continue
                detail.setdefault(t, {}).setdefault(sc, []).append(r)

    schools_out: dict[str, dict] = {}
    unmatched: list[str] = []
    dup_names: list[str] = []
    base_rows = cache["base"]
    seen_codes = set()
    for bkey, rows in base_rows.items():
        sido, sgg, kind = bkey.split("|")
        sl = pair_to_slug.get((sido, sgg))
        if not sl:
            continue
        nmap = by_slug_name.get(sl, {})
        for r in rows or []:
            sc = str(r.get("SCHUL_CODE") or "")
            if not sc or sc in seen_codes:
                continue
            # 폐교(CLOSE_YN)·폐지 예정(ABSCH_YN)은 나이스 schoolInfo 에 없으므로 건너뛴다
            if clean(r.get("CLOSE_YN")) == "Y" or clean(r.get("ABSCH_YN")) == "Y":
                continue
            seen_codes.add(sc)
            name = clean(r.get("SCHUL_NM"))
            key = re.sub(r"\s+", "", name)
            cands = nmap.get(key)
            if not cands:
                # 괄호 표기 제거·'제' 등 미세 차이 보정
                alt = re.sub(r"\(.*?\)", "", key)
                cands2 = []
                for nk, lst in nmap.items():
                    if nk == alt or nk.startswith(alt + "(") or alt.startswith(nk):
                        cands2.extend(lst)
                cands = cands2 or None
            if not cands:
                if sl in coords and (sido, sgg) in pair_to_slug:
                    unmatched.append(f"{sl}|{kind}|{name}")
                continue
            if len(cands) > 1:
                # 같은 이름이 여럿이면 학교급으로 가른다
                want = {"02": "초등", "03": "중학", "04": "고등", "05": "특수"}.get(kind, "")
                c2 = [c for c in cands if want and want in c.get("kind", "")]
                if len(c2) == 1:
                    cands = c2
                else:
                    dup_names.append(f"{sl}|{name}")
                    continue
            ns = cands[0]
            rec = build_record(r, detail)
            if rec:
                schools_out[ns["id"]] = rec

    out = {"year": cache.get("year", YEAR), "updated": datetime.now().strftime("%Y-%m-%d %H:%M"), "schools": schools_out}
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    type_counts = {t: len(rows) for t, rows in (cache.get("types") or {}).items()}
    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "year": cache.get("year", YEAR),
        "base_pairs": len(base_rows),
        "schoolinfo_schools": len(seen_codes),
        "matched_schools": len(schools_out),
        "unmatched_count": len(unmatched),
        "unmatched_sample": unmatched[:40],
        "dup_name_count": len(dup_names),
        "dup_name_sample": dup_names[:20],
        "type_pairs": type_counts,
        "schools_with": {
            "students": sum(1 for v in schools_out.values() if v.get("st")),
            "teachers": sum(1 for v in schools_out.values() if v.get("tc")),
            "clubs": sum(1 for v in schools_out.values() if v.get("cl")),
            "afterschool": sum(1 for v in schools_out.values() if v.get("af")),
            "meals": sum(1 for v in schools_out.values() if v.get("ml")),
            "lessons": sum(1 for v in schools_out.values() if v.get("ls")),
            "gender": sum(1 for v in schools_out.values() if v.get("gn")),
        },
        "fail": cache.get("fail", {}),
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 학교알리미 학교 {len(seen_codes):,}곳 중 {len(schools_out):,}곳 연결 · 미매칭 {len(unmatched)} · 중복이름 {len(dup_names)}")
    print("  포함:", meta["schools_with"])


TEACHER_ROLES = [("1", "교장"), ("2", "교감"), ("15", "수석교사"), ("3", "보직교사"), ("4", "일반교사"), ("5", "특수교사"),
                 ("6", "전문상담교사"), ("7", "사서교사"), ("8", "실기교사"), ("9", "보건교사"), ("10", "영양교사"),
                 ("11", "기간제교사"), ("13", "강사"), ("14", "원어민강사")]


def build_record(base: dict, detail: dict) -> dict | None:
    sc = str(base.get("SCHUL_CODE") or "")
    if not sc:
        return None
    kind = str(base.get("SCHUL_KND_SC_CODE") or "")
    rec: dict = {"sc": sc}
    lat, lng = num(base.get("LTTUD")), num(base.get("LGTUD"))
    if lat and lng:
        rec["la"] = round(float(lat), 5)
        rec["lo"] = round(float(lng), 5)

    # 09 학년별·학급별 학생수
    r09 = _first(detail.get("09", {}).get(sc, []))
    if r09 and clean(r09.get("PBAN_EXCP_YN")) != "Y":
        st = [num(r09.get("COL_S_SUM")), num(r09.get("COL_C_SUM")), num(r09.get("COL_SUM") or r09.get("COL_SUM_4")),
              num(r09.get("TEACH_CNT")), num(r09.get("TEACH_CAL"))]
        if any(v is not None for v in st):
            rec["st"] = st
        grades = {}
        if kind == "02":
            cols = [(str(i), f"COL_S{i}", f"COL_C{i}", f"COL_{i}") for i in range(1, 7)]
        elif kind == "03":
            cols = [(str(i), f"COL_S{8 + i}", f"COL_C{8 + i}", f"COL_{8 + i}") for i in range(1, 4)]
        elif kind == "04":
            cols = [(str(i), f"COL_S{13 + i}", f"COL_C{13 + i}", f"COL_{13 + i}") for i in range(1, 4)]
        else:
            cols = []
        for g, sk, ck, rk in cols:
            s, c, ratio = num(r09.get(sk)), num(r09.get(ck)), num(r09.get(rk))
            if (s or 0) > 0 or (c or 0) > 0:
                grades[g] = [s or 0, c or 0, ratio]
        if grades:
            rec["sg"] = grades
        # 특수학급(초·중·고) 합
        sp_c = sum((num(r09.get(k)) or 0) for k in ("COL_C7", "COL_C13", "COL_C17"))
        sp_s = sum((num(r09.get(k)) or 0) for k in ("COL_S7", "COL_S13", "COL_S17"))
        if sp_c or sp_s:
            rec["sp"] = [sp_c, sp_s]

    # 63 성별 학생수
    r63 = _first(detail.get("63", {}).get(sc, []))
    if r63:
        m = num(r63.get("COL_MSUM") if r63.get("COL_MSUM") is not None else r63.get("COL_MSUM4"))
        w = num(r63.get("COL_WSUM") if r63.get("COL_WSUM") is not None else r63.get("COL_WSUM4"))
        if m is not None or w is not None:
            rec["gn"] = [m or 0, w or 0]

    # 22 직위별 교원 현황
    r22 = _first(detail.get("22", {}).get(sc, []))
    if r22 and clean(r22.get("PBAN_EXCP_YN")) != "Y":
        tot, m, w = num(r22.get("COL_S")), num(r22.get("COL_SM")), num(r22.get("COL_SW"))
        by = [[label, num(r22.get(f"COL_{code}"))] for code, label in TEACHER_ROLES if (num(r22.get(f"COL_{code}")) or 0) > 0]
        if tot is not None or by:
            rec["tc"] = {"t": tot or 0, "m": m or 0, "w": w or 0, "by": by}

    # 56 동아리
    r56 = _first(detail.get("56", {}).get(sc, []))
    if r56 and clean(r56.get("PBAN_EXCP_YN")) != "Y":
        vals = [num(r56.get("CREAT_EXPER_ACT_CCCLU_FGR")), num(r56.get("CREAT_EXPER_ACT_STDNT_FGR")),
                num(r56.get("CREAT_EXPER_ACT_CCH_TCR_FGR")), num(r56.get("STDNT_SLCTL_CCCLU_FGR")),
                num(r56.get("STDNT_SLCTL_FGR")), num(r56.get("CCH_TCR_FGR"))]
        if any(v is not None for v in vals):
            rec["cl"] = [v or 0 for v in vals]

    # 59 방과후
    r59 = _first(detail.get("59", {}).get(sc, []))
    if r59 and clean(r59.get("PBAN_EXCP_YN")) != "Y":
        vals = [num(r59.get("SUM_ASL_PGM_FGR")), num(r59.get("SUM_ASL_REG_STDNT_FGR")), num(r59.get("ASL_PTPT_STDNT_FGR")),
                num(r59.get("ASL_CURR_PGM_FGR")), num(r59.get("ASL_CURR_REG_STDNT_FGR")),
                num(r59.get("ASL_SPABL_APTD_PGM_FGR")), num(r59.get("ASL_SPABL_APTD_REG_STDNT_FGR")),
                num(r59.get("ECC_PM_OPER_CCCLA_FGR")), num(r59.get("ECC_PM_PTPT_STDNT_FGR")),
                num(r59.get("ECC_DINNR_OPER_CCCLA_FGR")), num(r59.get("ECC_DINNR_PTPT_STDNT_FGR"))]
        if any(v is not None for v in vals):
            rec["af"] = [v or 0 for v in vals]

    # 34 급식 실시 현황
    r34 = _first(detail.get("34", {}).get(sc, []))
    if r34 and clean(r34.get("PBAN_EXCP_YN")) != "Y":
        place = []
        if clean(r34.get("COL_4")): place.append("식당")
        if clean(r34.get("COL_5")): place.append("교실")
        if clean(r34.get("COL_6")): place.append("식당+교실")
        if clean(r34.get("COL_7")): place.append("기타")
        rec["ml"] = {"op": clean(r34.get("OPER_MET_CODE")), "tot": num(r34.get("HAKSAENGSU_TOT")),
                     "n": num(r34.get("MLSV_STDNT_FGR")), "r": num(r34.get("KS_RATE")),
                     "nt": num(r34.get("NTRST_FGR")) or 0, "ck": num(r34.get("COOK_FGR")) or 0,
                     "ca": num(r34.get("COOAS_FGR")) or 0, "pl": "/".join(place)}

    # 08 수업일수·수업시수
    r08 = _first(detail.get("08", {}).get(sc, []))
    if r08 and clean(r08.get("PBAN_EXCP_YN")) != "Y":
        days = [num(r08.get(f"COL_{i}")) for i in range(1, 7)]
        days = [d for d in days if d]
        rec["ls"] = {"d": max(days) if days else None, "w": num(r08.get("WEEK_TOT_ITRT_HR_FGR")),
                     "tc": num(r08.get("ITRT_TCR_TOT_FGR")), "per": num(r08.get("PER_STUDAY_DAY"))}

    if len(rec) <= 1:
        return None
    return rec


if __name__ == "__main__":
    main()
