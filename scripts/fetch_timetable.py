#!/usr/bin/env python3
"""나이스(NEIS) 시간표 수집기 — `elsTimetable`·`misTimetable`·`hisTimetable`·`spsTimetable`.

이번 주(월~금)의 시간표를 학교별로 한 번에 받아, **학년별 대표 시간표(요일별 과목 목록)** 로
압축해 `data/neis_timetable.json` 에 저장한다.

- 시간표 API 는 학교(SD_SCHUL_CODE) + 기간(TI_FROM_YMD~TI_TO_YMD) 단위로만 조회된다.
  초등학교는 elsTimetable, 중학교는 misTimetable, 고등학교는 hisTimetable,
  특수학교는 spsTimetable, 각종·평생학교는 이름의 (초)/(중)/(고)에 맞는 API 를 쓴다.
  응답이 INFO-200 이면 다른 시간표 API 를 차례로 확인한다(예: 특수학교의 hisTimetable).
- 한 학교의 한 주 응답은 보통 1,000건 이하이지만 큰 학교는 넘을 수 있어, head 의
  list_total_count 를 보고 다음 페이지를 이어 받는다.
- 대표 학급은 그 학년에서 한 주 동안 수업이 가장 많이 잡힌 반으로 고른다(같으면 번호가 작은 반).
  과목은 PERIO 순으로 나열한다.
- 전남·광주 학교를 먼저 받고 이어서 전국을 받는다. 일별 호출 한도(ERROR-337)에 닿으면
  거기서 멈춰 캐시에 진행 상태를 저장하고, 다시 실행하면 남은 학교부터 이어 받는다.

환경변수
  NEIS_API_KEY   나이스 인증키
  TT_SCOPE       priority(전남·광주만) | nation(기본: 전국)
  TT_FROM / TT_TO  조회 기간 YYYYMMDD (기본: 이번 주 월요일 ~ 금요일)
  TT_MAX_CALLS   이번 실행 최대 학교 수 (기본 0 = 제한 없음)
  TT_WORKERS     병렬 스레드 수 (기본 6)
  TT_FRESH       1 이면 캐시 무시하고 다시 받음
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

BASE_URL = "https://open.neis.go.kr/hub/"
SCHOOLS_PATH = Path("data/neis_schools.json")
OUT_PATH = Path("data/neis_timetable.json")
META_PATH = Path("data/timetable_meta.json")
CACHE_PATH = Path("data/raw/timetable_cache.json")

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
SCOPE = os.environ.get("TT_SCOPE", "nation").strip()
MAX_CALLS = int(os.environ.get("TT_MAX_CALLS", "0"))
WORKERS = int(os.environ.get("TT_WORKERS", "6"))
FRESH = os.environ.get("TT_FRESH") == "1"

SIGUNGU_PRIORITY = [
    ("전라남도", "목포시"), ("전라남도", "무안군"),
    ("광주광역시", "북구"), ("광주광역시", "서구"), ("광주광역시", "광산구"), ("광주광역시", "남구"), ("광주광역시", "동구"),
    ("전라남도", "여수시"), ("전라남도", "순천시"), ("전라남도", "나주시"), ("전라남도", "광양시"),
]
KIND_PRIORITY = ["초등학교", "중학교", "고등학교", "특수학교"]
DOW = ["월", "화", "수", "목", "금"]
SKIP_SUBJECTS = {"토요휴업일", "일요휴업일", "공휴일", "재량휴업일", "휴업일", "방학"}


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def default_range() -> tuple[str, str]:
    today = date.today()
    mon = today - timedelta(days=today.weekday())
    fri = mon + timedelta(days=4)
    return mon.strftime("%Y%m%d"), fri.strftime("%Y%m%d")


def priority_key(s: dict):
    pair = (s.get("sido", ""), s.get("sigungu", ""))
    if pair in SIGUNGU_PRIORITY:
        sp = SIGUNGU_PRIORITY.index(pair)
    elif s.get("sido") == "전라남도":
        sp = 50
    elif s.get("sido") == "광주광역시":
        sp = 60
    else:
        sp = 90
    kp = KIND_PRIORITY.index(s["kind"]) if s.get("kind") in KIND_PRIORITY else 10
    return (sp, kp, s.get("name", ""))


def endpoints_for(school: dict) -> list[str]:
    kind = school.get("kind", "")
    if "특수" in kind:
        return ["spsTimetable", "hisTimetable", "misTimetable", "elsTimetable"]
    if "초등" in kind:
        return ["elsTimetable"]
    if "중학" in kind:
        return ["misTimetable"]
    if "고등" in kind or "고)" in kind or "(고" in kind or "평생학교(고" in kind:
        return ["hisTimetable"]
    if "각종" in kind or "평생" in kind:
        if "(초)" in kind:
            return ["elsTimetable", "misTimetable", "hisTimetable"]
        if "(중)" in kind:
            return ["misTimetable", "hisTimetable", "elsTimetable"]
        if "(고)" in kind:
            return ["hisTimetable", "misTimetable", "elsTimetable"]
        return ["hisTimetable", "misTimetable", "elsTimetable"]
    return ["hisTimetable", "misTimetable", "elsTimetable", "spsTimetable"]


def summarize(rows: list[dict], frm: str, to: str):
    """행 목록 → {"g": {"1": {"c": "1", "d": {"월": [과목…], …}}}, …} (자료 없으면 None)."""
    days = {}
    d = date(int(frm[:4]), int(frm[4:6]), int(frm[6:8]))
    end = date(int(to[:4]), int(to[4:6]), int(to[6:8]))
    while d <= end:
        if d.weekday() < 5:
            days[d.strftime("%Y%m%d")] = DOW[d.weekday()]
        d += timedelta(days=1)
    grid: dict[tuple[str, str], dict[str, dict[int, str]]] = {}
    for r in rows:
        ymd = clean(r.get("ALL_TI_YMD"))
        if ymd not in days:
            continue
        grade = clean(r.get("GRADE"))
        cls = clean(r.get("CLASS_NM"))
        subj = clean(r.get("ITRT_CNTNT"))
        perio = clean(r.get("PERIO"))
        if not grade or not cls or not subj or not perio or subj in SKIP_SUBJECTS:
            continue
        try:
            pno = int(perio)
        except ValueError:
            continue
        if len(subj) > 40:
            subj = subj[:40]
        grid.setdefault((grade, cls), {}).setdefault(days[ymd], {})[pno] = subj
    if not grid:
        return None

    def cls_key(c: str):
        return (0, int(c)) if c.isdigit() else (1, c)

    def grade_key(g: str):
        return (0, int(g)) if g.isdigit() else (1, g)

    by_grade: dict[str, list[tuple[str, int]]] = {}
    for (grade, cls), dd in grid.items():
        count = sum(len(v) for v in dd.values())
        by_grade.setdefault(grade, []).append((cls, count))
    out_g = {}
    for grade in sorted(by_grade, key=grade_key):
        # 대표 학급: 수업이 가장 많은 반, 같으면 번호가 작은 반
        cands = sorted(by_grade[grade], key=lambda x: (-x[1], cls_key(x[0])))
        cls = cands[0][0]
        dd = grid[(grade, cls)]
        out_d = {}
        for ymd in sorted(days):
            day = days[ymd]
            per = dd.get(day)
            if not per:
                continue
            out_d[day] = [per[p] for p in sorted(per)]
        if out_d:
            out_g[grade] = {"c": cls, "d": out_d}
    if not out_g:
        return None
    return {"g": out_g}


def fetch_endpoint(ep: str, school: dict, frm: str, to: str, session: requests.Session):
    """한 시간표 API 호출(페이지 이어 받기) → (행 목록 | None, 상태)."""
    rows: list[dict] = []
    page = 1
    total = None
    while True:
        params = {"KEY": NEIS_API_KEY, "Type": "json", "pIndex": page, "pSize": 1000,
                  "ATPT_OFCDC_SC_CODE": school["office_code"], "SD_SCHUL_CODE": school["code"],
                  "TI_FROM_YMD": frm, "TI_TO_YMD": to}
        data = None
        for attempt in range(4):
            try:
                resp = session.get(BASE_URL + ep, params=params, timeout=90)
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception:  # noqa: BLE001
                if attempt == 3:
                    raise
                time.sleep(1.2 * (attempt + 1))
        if ep not in data:
            res = data.get("RESULT") or {}
            code = res.get("CODE", "")
            if code == "INFO-200":
                return rows if rows else None, "ok"
            if code == "ERROR-337":
                return None, "limit"
            return None, f"err:{code}:{res.get('MESSAGE', '')}"
        blocks = data[ep]
        if total is None:
            for h in blocks[0].get("head", []):
                if "list_total_count" in h:
                    total = int(h["list_total_count"])
        page_rows = blocks[1].get("row", []) if len(blocks) > 1 else []
        rows.extend(page_rows)
        if not page_rows or (total is not None and len(rows) >= total) or len(page_rows) < 1000 or page >= 5:
            break
        page += 1
        time.sleep(0.02)
    return rows, "ok"


def fetch_school(school: dict, frm: str, to: str, session: requests.Session):
    for i, ep in enumerate(endpoints_for(school)):
        rows, status = fetch_endpoint(ep, school, frm, to, session)
        if status == "limit":
            return None, "limit"
        if status != "ok":
            return None, status
        if rows:
            tt = summarize(rows, frm, to)
            if tt:
                tt["ep"] = ep
                return tt, "ok"
        # 첫 API 가 비어 있으면(INFO-200) 다음 API 후보 시도 — 특수·각종학교만 후보가 여럿
        if i + 1 >= len(endpoints_for(school)):
            break
    return None, "ok"


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다. (기존 데이터 유지)")
        sys.exit(0)
    frm = os.environ.get("TT_FROM", "").strip() or default_range()[0]
    to = os.environ.get("TT_TO", "").strip() or default_range()[1]
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    targets = [s for s in schools if s.get("sido") and s.get("sigungu") and s.get("office_code") and s.get("code")]
    targets.sort(key=priority_key)
    if SCOPE == "priority":
        scoped = [s for s in targets if s["sido"] in ("전라남도", "광주광역시")]
    else:
        scoped = targets

    cache: dict = {"from": frm, "to": to, "items": {}}
    if CACHE_PATH.exists() and not FRESH:
        try:
            old = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if old.get("from") == frm and old.get("to") == to:
                cache = old
        except Exception:  # noqa: BLE001
            pass
    items: dict[str, dict | None] = cache.get("items", {})

    todo = [s for s in scoped if s["id"] not in items]
    print(f"시간표 수집({SCOPE}): {frm}~{to} · 대상 {len(scoped):,}교 중 남은 {len(todo):,}교 · 최대 호출 {MAX_CALLS or '무제한'} · 스레드 {WORKERS}")

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    calls = 0
    done_today = 0
    limit_hit = False
    errors = 0
    started = time.time()
    lock = threading.Lock()
    stop = threading.Event()

    def save_cache():
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps({"from": frm, "to": to, "items": items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    def work(s: dict):
        nonlocal calls, done_today, limit_hit, errors
        try:
            data, status = fetch_school(s, frm, to, session)
        except Exception as e:  # noqa: BLE001
            with lock:
                errors += 1
                print("  실패", s["name"], e)
            return
        with lock:
            if status == "limit":
                limit_hit = True
                stop.set()
                print("일별 호출 한도(ERROR-337)에 도달 — 여기까지 저장합니다.")
                return
            if status != "ok":
                errors += 1
                print("  응답 이상", s["name"], status)
                return
            items[s["id"]] = data
            done_today += 1
            if done_today % 250 == 0:
                now = time.time() - started
                print(f"  {done_today:,}교 완료 ({calls}호출, {now:.0f}초, {done_today / max(now, 0.1):.1f}교/초)")
                save_cache()

    batch = WORKERS
    with ThreadPoolExecutor(max_workers=max(1, WORKERS)) as pool:
        i = 0
        while i < len(todo) and not stop.is_set():
            if MAX_CALLS and calls >= MAX_CALLS:
                break
            chunk = []
            while i < len(todo) and len(chunk) < batch:
                if MAX_CALLS and calls + len(chunk) >= MAX_CALLS:
                    break
                chunk.append(todo[i])
                i += 1
            if not chunk:
                break
            calls += len(chunk)
            for _ in pool.map(work, chunk):
                pass
            if limit_hit:
                calls -= 1
                break
            time.sleep(0.02)

    save_cache()

    schools_out = {sid: v for sid, v in items.items() if v}
    OUT_PATH.write_text(json.dumps({
        "from": frm, "to": to,
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "schools": schools_out,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    total_grades = sum(len(v.get("g", {})) for v in schools_out.values())
    meta = {
        "from": frm, "to": to,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scope": SCOPE,
        "target_scoped": len(scoped),
        "collected_schools": len(items),
        "schools_with_timetable": len(schools_out),
        "total_grades": total_grades,
        "calls_this_run": calls,
        "done_this_run": done_today,
        "limit_hit": limit_hit,
        "errors": errors,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 학교 {len(items):,}/{len(scoped):,} · 시간표 있는 학교 {len(schools_out):,} · 학년 {total_grades:,} · 이번 호출 {calls}회 · 완료 {done_today}교"
          + (" · 한도 도달" if limit_hit else ""))


if __name__ == "__main__":
    main()
