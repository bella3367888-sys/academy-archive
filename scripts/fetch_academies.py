import json
import os
import re
import time
import requests
from datetime import datetime
from pathlib import Path

NEIS_API_KEY = os.environ.get("NEIS_API_KEY", "").strip()
OUT_PATH = Path("data/academies.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

API_URL = "https://open.neis.go.kr/hub/acaInsTiInfo"

# 전국 17개 시도교육청 코드 (기본: 전남 Q10, 광주 F10, 서울 B10, 경기 J10, 부산 C10 등 확장 가능)
EDU_OFFICES = os.environ.get(
    "EDU_OFFICES",
    "Q10,F10,B10,J10,C10,D10,E10,G10,H10,I10,K10,M10,N10,P10,R10,S10,T10",
).split(",")

CATEGORY_RULES = [
    ("영어·수학", ["영어", "수학", "외국어", "어학", "영수"]),
    ("입시·보습", ["보습", "입시", "검정", "종합", "논술", "국어", "과학"]),
    ("예체능", ["음악", "피아노", "미술", "태권도", "무용", "발레", "체육", "바둑"]),
    ("코딩·컴퓨터", ["컴퓨터", "코딩", "정보", "로봇", "IT", "프로그래밍"]),
]


def infer_category(text: str) -> str:
    for cat, kws in CATEGORY_RULES:
        if any(k in text for k in kws):
            return cat
    return "기타교습"


def extract_first_won(text: str) -> int:
    # 예: "초등영어:180000" 또는 "240,000원" 등에서 첫 금액 추출
    nums = re.findall(r"\d[\d,]{3,}", text or "")
    for n in nums:
        val = int(n.replace(",", ""))
        if 10000 <= val <= 5000000:
            return val
    return 0


def fetch_office_page(office_code: str, page: int, size: int = 100) -> list[dict]:
    params = {
        "KEY": NEIS_API_KEY,
        "Type": "json",
        "pIndex": page,
        "pSize": size,
        "ATPT_OFCDC_SC_CODE": office_code.strip(),
    }
    for attempt in range(3):
        try:
            resp = requests.get(API_URL, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("acaInsTiInfo")
            if not blocks or len(blocks) < 2:
                return []
            return blocks[1].get("row", [])
        except Exception as e:
            if attempt == 2:
                raise
            print(f"[{office_code} Page {page}] 재시도 {attempt + 1}/2 ({e})")
            time.sleep(1.5)
    return []


def main():
    if not NEIS_API_KEY:
        print("NEIS_API_KEY 환경변수가 없어 기존 data/academies.json을 유지합니다.")
        return

    max_pages_per_office = int(os.environ.get("MAX_PAGES", "5"))
    today = datetime.now().strftime("%Y-%m-%d")
    all_items = {}

    for office in EDU_OFFICES:
        office = office.strip()
        if not office:
            continue
        for page in range(1, max_pages_per_office + 1):
            try:
                rows = fetch_office_page(office, page, size=100)
                if not rows:
                    break
                for r in rows:
                    aca_id = (r.get("ACA_ASNUM") or "").strip()
                    name = (r.get("ACA_NM") or "").strip()
                    if not aca_id or not name:
                        continue
                    addr = f"{r.get('FA_RDNMA') or ''} {r.get('FA_RDNDA') or ''}".strip()
                    parts = addr.split()
                    sido = parts[0] if len(parts) >= 1 else (r.get("ATPT_OFCDC_SC_NM") or "")
                    sigungu = (r.get("ADMST_ZONE_NM") or (parts[1] if len(parts) >= 2 else "")).strip()
                    course = (r.get("LE_CRSE_NM") or r.get("REALM_SC_NM") or "일반교습").strip()
                    tuition_raw = r.get("PSNBY_THCC_CNTNT") or ""
                    tuition = extract_first_won(tuition_raw)

                    try:
                        cap = int(r.get("TOFOR_SMTOT") or 0)
                    except ValueError:
                        cap = 0

                    all_items[aca_id] = {
                        "id": aca_id,
                        "name": name,
                        "type": (r.get("ACA_INSTI_SC_NM") or "학원").strip(),
                        "sido": sido,
                        "sigungu": sigungu,
                        "addr": addr or f"{sido} {sigungu}".strip(),
                        "category": infer_category(f"{name} {course} {r.get('REALM_SC_NM') or ''}"),
                        "course": course,
                        "tuition": tuition,
                        "capacity": cap,
                        "updated_at": (r.get("LOAD_DTM") or today)[:10],
                    }
                print(f"[{office} Page {page}] {len(rows)}건 수집 (누적 {len(all_items)}건)")
                time.sleep(0.2)
            except Exception as e:
                print(f"[{office} Page {page}] 중단: {e}")
                break

    if all_items:
        result = sorted(all_items.values(), key=lambda x: (x["sido"], x["sigungu"], x["name"]))
        OUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"저장 완료: {OUT_PATH} (총 {len(result)}건)")
    else:
        print("신규 수집 데이터가 없어 기존 데이터를 유지합니다.")


if __name__ == "__main__":
    main()
