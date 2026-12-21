#!/usr/bin/env python3
"""나이스(NEIS) 학급정보 수집기 — `open.neis.go.kr/hub/classInfo`.

학교별로 학년·반(CLASS_NM) 편성 정보를 받아 **학년별 반 수와 총 학급 수**를
`data/neis_classes.json` 에 저장한다.

classInfo 는 학교(SD_SCHUL_CODE) 단위로만 조회된다(교육청 단위 전체 조회 불가).
응답에는 최근 2개 학년도(AY)의 학년·반 행이 오는데, 한 반이 여러 학과(DDDEP_NM)로
나뉘어 같은 CLASS_NM 이 반복되는 경우가 있어
(AY, GRADE, DGHT_CRSE_SC_NM, ORD_SC_NM, DDDEP_NM, CLASS_NM) 묶음으로 중복을 제거한다.
가장 최근 학년도(AY) 기준으로 학년별 반 수를 센다.

전남·광주 학교를 먼저 받고 이어서 전국을 받는다. 일별 호출 한도(ERROR-337)에 닿으면
거기서 멈춰 캐시에 진행 상태를 저장하므로, 다시 실행하면 남은 학교부터 이어 받는다.

환경변수
  NEIS_API_KEY     나이스 인증키
  CLASS_SCOPE      priority(전남·광주만) | nation(기본: 전국)
  CLASS_MAX_CALLS  이번 실행 최대 호출 수 (기본 0 = 제한 없음)
  CLASS_WORKERS    병렬 스레드 수 (기본 6)
  CLASS_FRESH      1 이면 캐시 무시하고 다시 받음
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

API_URL = "https://open.neis.go.kr/hub/classInfo"
SCHOOLS_PATH = Path("data/neis_schools.json")
OUT_PATH = Path("data/neis_classes.json")
META_PATH = Path("data/classes_meta.json")
CACHE_PATH = Path("data/raw/classes_cache.json")

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
SCOPE = os.environ.get("CLASS_SCOPE", "nation").strip()
MAX_CALLS = int(os.environ.get("CLASS_MAX_CALLS", "0"))
WORKERS = int(os.environ.get("CLASS_WORKERS", "6"))
FRESH = os.environ.get("CLASS_FRESH") == "1"

SIGUNGU_PRIORITY = [
    ("전라남도", "목포시"), ("전라남도", "무안군"),
    ("광주광역시", "북구"), ("광주광역시", "서구"), ("광주광역시", "광산구"), ("광주광역시", "남구"), ("광주광역시", "동구"),
    ("전라남도", "여수시"), ("전라남도", "순천시"), ("전라남도", "나주시"), ("전라남도", "광양시"),
]
KIND_PRIORITY = ["초등학교", "중학교", "고등학교", "특수학교"]


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def priority_key(s: dict):
    pair = (s.get("sido", ""), s.get("sigungu", ""))
    if pair in SIGUNGU_PRIORITY:
        sp = SIGUNGU_PRIORITY.index(pair)
    elif s.get("sido") == "전라남도":
        sp = 50
    elif s.get("sido") == "광주광역시":
        sp = 60
    elif s.get("sido") in ("전라남도", "광주광역시"):
        sp = 55
    else:
        sp = 90
    kp = KIND_PRIORITY.index(s["kind"]) if s.get("kind") in KIND_PRIORITY else 10
    return (sp, kp, s.get("name", ""))


def summarize(rows: list[dict]):
    """행 목록 → {"ay": "2026", "g": {"1": 5, ...}, "n": 19} (자료 없으면 None)."""
    if not rows:
        return None
    by_ay: dict[str, set] = {}
    for r in rows:
        ay = clean(r.get("AY"))
        grade = clean(r.get("GRADE"))
        cls = clean(r.get("CLASS_NM"))
        if not ay or not grade or not cls:
            continue
        key = (grade, clean(r.get("DGHT_CRSE_SC_NM")), clean(r.get("ORD_SC_NM")), clean(r.get("DDDEP_NM")), cls)
        by_ay.setdefault(ay, set()).add(key)
    usable = {ay: ks for ay, ks in by_ay.items() if ks}
    if not usable:
        return None
    ay = max(usable)
    grades: dict[str, int] = {}
    for grade, *_rest in usable[ay]:
        grades[grade] = grades.get(grade, 0) + 1
    # 학년 순 정렬 (숫자가 아니면 뒤로)
    def gkey(g):
        return (0, int(g)) if g.isdigit() else (1, g)
    grades = {g: grades[g] for g in sorted(grades, key=gkey)}
    return {"ay": ay, "g": grades, "n": sum(grades.values())}


def fetch_school(school: dict, session: requests.Session):
    params = {"KEY": NEIS_API_KEY, "Type": "json", "pIndex": 1, "pSize": 1000,
              "ATPT_OFCDC_SC_CODE": school["office_code"], "SD_SCHUL_CODE": school["code"]}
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
    if "classInfo" not in data:
        res = data.get("RESULT") or {}
        code = res.get("CODE", "")
        if code == "INFO-200":
            return None, "ok"
        if code == "ERROR-337":
            return None, "limit"
        return None, f"err:{code}:{res.get('MESSAGE', '')}"
    blocks = data["classInfo"]
    rows = blocks[1].get("row", []) if len(blocks) > 1 else []
    return summarize(rows), "ok"


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다. (기존 데이터 유지)")
        sys.exit(0)
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    targets = [s for s in schools if s.get("sido") and s.get("sigungu") and s.get("office_code") and s.get("code")]
    targets.sort(key=priority_key)
    if SCOPE == "priority":
        scoped = [s for s in targets if s["sido"] in ("전라남도", "광주광역시")]
    else:
        scoped = targets

    cache: dict = {"items": {}}
    if CACHE_PATH.exists() and not FRESH:
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {"items": {}}
    items: dict[str, dict | None] = cache.get("items", {})

    todo = [s for s in scoped if s["id"] not in items]
    print(f"학급정보 수집({SCOPE}): 대상 {len(scoped):,}교 중 남은 {len(todo):,}교 · 최대 호출 {MAX_CALLS or '무제한'} · 스레드 {WORKERS}")

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    calls = 0
    done_today = 0
    limit_hit = False
    errors = 0
    started = time.time()
    lock = threading.Lock()
    stop = threading.Event()

    def work(s: dict):
        nonlocal calls, done_today, limit_hit, errors
        try:
            data, status = fetch_school(s, session)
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
                save_cache(items)

    def save_cache(it):
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps({"items": it}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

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

    save_cache(items)

    schools_out = {sid: v for sid, v in items.items() if v}
    OUT_PATH.write_text(json.dumps({
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "schools": schools_out,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    total_classes = sum(v.get("n", 0) for v in schools_out.values())
    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scope": SCOPE,
        "target_scoped": len(scoped),
        "collected_schools": len(items),
        "schools_with_classes": len(schools_out),
        "total_classes": total_classes,
        "calls_this_run": calls,
        "done_this_run": done_today,
        "limit_hit": limit_hit,
        "errors": errors,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 학교 {len(items):,}/{len(scoped):,} · 학급 있는 학교 {len(schools_out):,} · 총 학급 {total_classes:,} · 이번 호출 {calls}회 · 완료 {done_today}교"
          + (" · 한도 도달" if limit_hit else ""))


if __name__ == "__main__":
    main()
