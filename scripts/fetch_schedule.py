#!/usr/bin/env python3
"""나이스(NEIS) 학사일정 수집기 — `open.neis.go.kr/hub/SchoolSchedule`.

이번 달 1일 ~ 다음 달 말일 범위의 학교별 학사일정(방학식·개학식·시험·재량휴업일 등)을
학교별로 수집한다. 나이스 학사일정 API 는 학교(SD_SCHUL_CODE) 단위로만 조회되므로
전남·광주 학교부터 우선순위 순으로 받고, 일별 호출 한도(ERROR-337)에 닿으면 거기서
멈춰 진행 상태를 저장한다(다음 실행 때 이어서 수집).

환경변수
  NEIS_API_KEY   나이스 인증키
  SCHED_MAX_CALLS  이번 실행 최대 호출 수 (기본 600, 0=제한 없음)
  SCHED_SCOPE    priority(기본: 전남·광주만) | nation(전국)
  SCHED_WORKERS  병렬 수집 스레드 수 (기본 4)
  SCHED_FROM / SCHED_TO  조회 기간 YYYYMMDD (기본: 이번 달 1일 ~ 다음 달 말일)
  SCHED_FRESH   1 이면 캐시 무시하고 다시 받음
"""
from __future__ import annotations

import calendar
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

import requests

API_URL = "https://open.neis.go.kr/hub/SchoolSchedule"
SCHOOLS_PATH = Path("data/neis_schools.json")
OUT_PATH = Path("data/neis_schedule.json")
META_PATH = Path("data/schedule_meta.json")
CACHE_PATH = Path("data/raw/schedule_cache.json")

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
MAX_CALLS = int(os.environ.get("SCHED_MAX_CALLS", "600"))
SCOPE = os.environ.get("SCHED_SCOPE", "priority").strip()
WORKERS = int(os.environ.get("SCHED_WORKERS", "4"))
FRESH = os.environ.get("SCHED_FRESH") == "1"

SIGUNGU_PRIORITY = [
    ("전라남도", "목포시"), ("전라남도", "무안군"),
    ("광주광역시", "북구"), ("광주광역시", "서구"), ("광주광역시", "광산구"), ("광주광역시", "남구"), ("광주광역시", "동구"),
    ("전라남도", "여수시"), ("전라남도", "순천시"), ("전라남도", "나주시"), ("전라남도", "광양시"),
]
KIND_PRIORITY = ["초등학교", "중학교", "고등학교", "특수학교"]

GRADE_KEYS = ["ONE_GRADE_EVENT_YN", "TW_GRADE_EVENT_YN", "THREE_GRADE_EVENT_YN",
              "FR_GRADE_EVENT_YN", "FIV_GRADE_EVENT_YN", "SIX_GRADE_EVENT_YN"]


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def default_range() -> tuple[str, str]:
    today = date.today()
    first = today.replace(day=1)
    if first.month == 12:
        ny, nm = first.year + 1, 1
    else:
        ny, nm = first.year, first.month + 1
    last = date(ny, nm, calendar.monthrange(ny, nm)[1])
    return first.strftime("%Y%m%d"), last.strftime("%Y%m%d")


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


def grade_text(row: dict) -> str:
    flags = [str(row.get(k) or "").upper() == "Y" for k in GRADE_KEYS]
    if all(flags):
        return ""
    on = [str(i + 1) for i, f in enumerate(flags) if f]
    if not on:
        return ""
    if on == [str(i + 1) for i in range(len(on))] and len(on) <= 6:
        return f"{on[0]}-{on[-1]}" if len(on) > 1 else on[0]
    return ",".join(on)


def normalize_event(row: dict) -> list | None:
    ymd = clean(row.get("AA_YMD"))
    name = clean(row.get("EVENT_NM"))
    if not ymd or not name:
        return None
    sbtr = clean(row.get("SBTR_DD_SC_NM"))
    if sbtr == "해당없음":
        sbtr = ""
    return [ymd, name, grade_text(row), sbtr]


def fetch_school(school: dict, start: str, end: str, session: requests.Session):
    params = {"KEY": NEIS_API_KEY, "Type": "json", "pIndex": 1, "pSize": 1000,
              "ATPT_OFCDC_SC_CODE": school["office_code"], "SD_SCHUL_CODE": school["code"],
              "AA_FROM_YMD": start, "AA_TO_YMD": end}
    for attempt in range(4):
        try:
            resp = session.get(API_URL, params=params, timeout=90)
            resp.raise_for_status()
            data = resp.json()
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(1.2 * (attempt + 1))
    if "SchoolSchedule" not in data:
        res = data.get("RESULT") or {}
        code = res.get("CODE", "")
        if code == "INFO-200":
            return [], "ok"
        if code == "ERROR-337":
            return None, "limit"
        return None, f"err:{code}:{res.get('MESSAGE', '')}"
    blocks = data["SchoolSchedule"]
    rows = blocks[1].get("row", []) if len(blocks) > 1 else []
    events: dict[str, list] = {}
    for r in rows:
        ev = normalize_event(r)
        if not ev:
            continue
        # 같은 날 같은 행사 중복 제거(주간/야간 과정 등으로 중복 내려오는 경우)
        key = f"{ev[0]}|{ev[1]}|{ev[2]}|{ev[3]}"
        events.setdefault(key, ev)
    out = sorted(events.values(), key=lambda x: (x[0], x[1]))
    return out, "ok"


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다.")
        sys.exit(0)
    start = os.environ.get("SCHED_FROM", "").strip() or default_range()[0]
    end = os.environ.get("SCHED_TO", "").strip() or default_range()[1]
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    targets = [s for s in schools if s.get("sido") and s.get("sigungu") and s.get("office_code") and s.get("code")]
    targets.sort(key=priority_key)
    if SCOPE == "nation":
        scoped = targets
    else:
        scoped = [s for s in targets if s["sido"] in ("전라남도", "광주광역시")]

    cache = {"from": start, "to": end, "items": {}}
    if CACHE_PATH.exists() and not FRESH:
        try:
            old = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if old.get("from") == start and old.get("to") == end:
                cache = old
        except Exception:  # noqa: BLE001
            pass
    items: dict[str, list] = cache.get("items", {})

    todo = [s for s in scoped if s["id"] not in items]
    print(f"학사일정 수집({SCOPE}): {start}~{end} · 대상 {len(scoped):,}교 중 남은 {len(todo):,}교 · 최대 호출 {MAX_CALLS or '무제한'} · 스레드 {WORKERS}")

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    calls = 0
    done_today = 0
    limit_hit = False
    errors = 0
    started = time.time()
    lock = threading.Lock()
    stop = threading.Event()
    state = {"disp": 0}

    def work(s: dict):
        nonlocal calls, done_today, limit_hit, errors
        try:
            evs, status = fetch_school(s, start, end, session)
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
            items[s["id"]] = evs
            done_today += 1
            if done_today % 100 == 0:
                now = time.time() - started
                print(f"  {done_today:,}교 완료 ({now:.0f}초, {done_today / max(now, 0.1):.1f}교/초)")
                cache["items"] = items
                CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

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
            # 한도로 중단된 경우 남은 호출 수 보정
            if limit_hit:
                calls -= 1
                break
            time.sleep(0.02)

    cache["items"] = items
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    schools_out = {sid: evs for sid, evs in items.items() if evs}
    total_events = sum(len(v) for v in schools_out.values())
    OUT_PATH.write_text(json.dumps({
        "from": start, "to": end,
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "schools": schools_out,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "from": start, "to": end,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scope": SCOPE,
        "target_scoped": len(scoped),
        "collected_schools": len(items),
        "schools_with_events": len(schools_out),
        "events": total_events,
        "calls_this_run": calls,
        "done_this_run": done_today,
        "limit_hit": limit_hit,
        "errors": errors,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 학교 {len(items):,}/{len(scoped):,} · 일정 {total_events:,}건 · 이번 호출 {calls}회 · 완료 {done_today}교"
          + (" · 한도 도달" if limit_hit else ""))


if __name__ == "__main__":
    main()
