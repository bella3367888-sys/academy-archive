#!/usr/bin/env python3
"""나이스(NEIS) 급식식단 수집기 — `open.neis.go.kr/hub/mealServiceDietInfo`.

학교별로 최근~예정 5~8일(기본: 어제 ~ 6일 뒤)의 급식 식단(요리명·알레르기 번호·칼로리)을
한 번의 호출(기간 조회)로 받는다. 나이스 급식 API 는 학교(SD_SCHUL_CODE) 단위로만
조회되므로 전남·광주 학교부터 우선순위 순으로 받고, 일별 호출 한도(ERROR-337)에 닿으면
거기서 멈춰 진행 상태를 저장한다(다음 실행 때 이어서 수집).

환경변수
  NEIS_API_KEY   나이스 인증키
  MEAL_MAX_CALLS 이번 실행 최대 호출 수 (기본 600, 0=제한 없음)
  MEAL_FROM / MEAL_TO  조회 기간 YYYYMMDD (기본: 어제 ~ 6일 뒤)
  MEAL_FRESH     1 이면 캐시 무시하고 다시 받음
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

API_URL = "https://open.neis.go.kr/hub/mealServiceDietInfo"
SCHOOLS_PATH = Path("data/neis_schools.json")
OUT_PATH = Path("data/neis_meals.json")
META_PATH = Path("data/meals_meta.json")
CACHE_PATH = Path("data/raw/meals_cache.json")

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
MAX_CALLS = int(os.environ.get("MEAL_MAX_CALLS", "600"))
FRESH = os.environ.get("MEAL_FRESH") == "1"

SIGUNGU_PRIORITY = [
    ("전라남도", "목포시"), ("전라남도", "무안군"),
    ("광주광역시", "북구"), ("광주광역시", "서구"), ("광주광역시", "광산구"), ("광주광역시", "남구"), ("광주광역시", "동구"),
    ("전라남도", "여수시"), ("전라남도", "순천시"), ("전라남도", "나주시"), ("전라남도", "광양시"),
]
KIND_PRIORITY = ["초등학교", "중학교", "고등학교", "특수학교"]

BR_RE = re.compile(r"<br\s*/?>", re.I)
ALLERGY_RE = re.compile(r"^(.*?)\s*\(([0-9.]+)\)\s*$")


def clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def default_range() -> tuple[str, str]:
    today = date.today()
    return (today - timedelta(days=1)).strftime("%Y%m%d"), (today + timedelta(days=6)).strftime("%Y%m%d")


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


def parse_dishes(raw: str) -> list[list[str]]:
    out = []
    for chunk in BR_RE.split(raw or ""):
        item = clean(chunk).replace("\u00a0", " ")
        if not item:
            continue
        m = ALLERGY_RE.match(item)
        if m:
            out.append([clean(m.group(1)), m.group(2)])
        else:
            out.append([item, ""])
    return out


def parse_kcal(raw: str) -> str:
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", raw or "")
    return m.group(1) if m else ""


def normalize_meal(row: dict) -> list | None:
    ymd = clean(row.get("MLSV_YMD"))
    code = clean(row.get("MMEAL_SC_CODE"))
    if not ymd or not code:
        return None
    return [ymd, code, parse_kcal(clean(row.get("CAL_INFO"))), parse_dishes(clean(row.get("DDISH_NM")))]


def fetch_school(school: dict, start: str, end: str, session: requests.Session):
    params = {"KEY": NEIS_API_KEY, "Type": "json", "pIndex": 1, "pSize": 100,
              "ATPT_OFCDC_SC_CODE": school["office_code"], "SD_SCHUL_CODE": school["code"],
              "MLSV_FROM_YMD": start, "MLSV_TO_YMD": end}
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
    if "mealServiceDietInfo" not in data:
        res = data.get("RESULT") or {}
        code = res.get("CODE", "")
        if code == "INFO-200":
            return [], "ok"
        if code == "ERROR-337":
            return None, "limit"
        return None, f"err:{code}:{res.get('MESSAGE', '')}"
    blocks = data["mealServiceDietInfo"]
    rows = blocks[1].get("row", []) if len(blocks) > 1 else []
    dedup: dict[str, list] = {}
    for r in rows:
        m = normalize_meal(r)
        if not m:
            continue
        # [날짜, 식사코드] 하나로 합치기 (중복 행이 오면 요리 목록을 합친다)
        key = f"{m[0]}|{m[1]}"
        if key in dedup:
            have = {d[0] for d in dedup[key][3]}
            for d in m[3]:
                if d[0] not in have:
                    dedup[key][3].append(d)
        else:
            dedup[key] = m
    out = sorted(dedup.values(), key=lambda x: (x[0], x[1]))
    return out, "ok"


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 수집을 건너뜁니다.")
        sys.exit(0)
    start = os.environ.get("MEAL_FROM", "").strip() or default_range()[0]
    end = os.environ.get("MEAL_TO", "").strip() or default_range()[1]
    schools = json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    targets = [s for s in schools if s.get("sido") and s.get("sigungu") and s.get("office_code") and s.get("code")]
    targets.sort(key=priority_key)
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
    print(f"급식식단 수집: {start}~{end} · 대상 {len(scoped):,}교 중 남은 {len(todo):,}교 · 최대 호출 {MAX_CALLS or '무제한'}")

    session = requests.Session()
    session.headers.update({"User-Agent": "AcademyArchive/1.0 (+https://academy-archive-34d.pages.dev)"})
    calls = 0
    done_today = 0
    limit_hit = False
    errors = 0
    started = time.time()
    for s in todo:
        if MAX_CALLS and calls >= MAX_CALLS:
            break
        calls += 1
        try:
            meals, status = fetch_school(s, start, end, session)
        except Exception as e:  # noqa: BLE001
            errors += 1
            print("  실패", s["name"], e)
            continue
        if status == "limit":
            limit_hit = True
            calls -= 1
            print("일별 호출 한도(ERROR-337)에 도달 — 여기까지 저장합니다.")
            break
        if status != "ok":
            errors += 1
            print("  응답 이상", s["name"], status)
            continue
        items[s["id"]] = meals or []
        done_today += 1
        if done_today % 100 == 0:
            print(f"  {done_today:,}교 완료 ({calls}호출, {time.time() - started:.0f}초)")
            cache["items"] = items
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        time.sleep(0.03)

    cache["items"] = items
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    schools_out = {sid: m for sid, m in items.items() if m}
    total_days = sum(len({m[0] for m in v}) for v in schools_out.values())
    total_meals = sum(len(v) for v in schools_out.values())
    OUT_PATH.write_text(json.dumps({
        "from": start, "to": end,
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "schools": schools_out,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "from": start, "to": end,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "target_scoped": len(scoped),
        "collected_schools": len(items),
        "schools_with_meals": len(schools_out),
        "meal_days": total_days,
        "meals": total_meals,
        "calls_this_run": calls,
        "done_this_run": done_today,
        "limit_hit": limit_hit,
        "errors": errors,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {OUT_PATH} — 학교 {len(items):,}/{len(scoped):,} · 급식 {total_meals:,}끼(날짜 {total_days:,}) · 이번 호출 {calls}회 · 완료 {done_today}교"
          + (" · 한도 도달" if limit_hit else ""))


if __name__ == "__main__":
    main()
