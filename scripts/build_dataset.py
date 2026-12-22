#!/usr/bin/env python3
"""NEIS 실시간 학원·교습소 데이터 + 공공데이터포털/교육청 파일데이터 병합.

입력
  data/neis_academies.json     scripts/fetch_academies.py 가 나이스 API에서 전수 수집
  data/raw/**                  scripts/fetch_public_datasets.py 가 내려받은 파일데이터
                               (없으면 data/academies.json.gz 만으로도 빌드 가능)

출력
  data/academies.json          사이트 빌드용 정규화 데이터 (학원 1곳 = 1레코드)
  data/academies.json.gz       위 파일의 gzip (저장소 커밋용)
  data/dataset_meta.json       수록 건수·교습비 포함 건수·지역 수 등 통계

사용법
  python3 scripts/build_dataset.py [--refresh-cache] [--eval]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_datasets as pd  # noqa: E402

NEIS_PATH = Path("data/neis_academies.json")
OUT_PATH = Path("data/academies.json")
OUT_GZ_PATH = Path("data/academies.json.gz")
META_PATH = Path("data/dataset_meta.json")
REGION_CACHE = Path("data/raw/_regional_agg.json")

TUITION_RE = re.compile(r"(?:^|,\s*)([^:]+?):\s*(\d[\d,]*)\s*(?=,|$)")

# 최신 자료를 우선한다. (같은 학원이 여러 출처에 있으면 앞쪽 출처를 쓴다)
SOURCE_PRIORITY = [
    "seoul",
    "15053961",
    "15053960",
    "15029333",
    "15126367",
    "15126426",
    "15016662",
    "15023653",
    "15015298",
    "3044325",
    "3044494",
    "15124486",
    "15106705",
    "15029550",
    "15053372",
    "15053373",
    "15015227",
    "15095323",
    "15048352",
    "15048353",
    "15126454",
    "15005177",
    "15015504",
    "15015190",
    "15045144",
    "15053529",
    "15053240",
]
PRIORITY_RANK = {k: i for i, k in enumerate(SOURCE_PRIORITY)}

CATEGORY_RULES = [
    ("코딩·컴퓨터", ["컴퓨터", "코딩", "프로그래밍", "로봇", "소프트웨어", "게임", "웹디자인", "정보처리", "인공지능", "AI"]),
    ("예체능", ["피아노", "미술", "음악", "태권도", "무용", "발레", "댄스", "바둑", "바이올린", "첼로", "기타", "드럼", "보컬", "실용음악", "연기", "연극", "영화", "체육", "축구", "농구", "수영", "검도", "유도", "합기도", "주짓수", "방송", "모델", "성악", "국악", "가야금", "플루트", "클라리넷", "색소폰", "요가", "필라테스", "발레", "웹툰", "만화", "애니", "공예", "도예", "서예", "사진"]),
    ("직업·자격", ["미용", "제과", "제빵", "바리스타", "간호", "요리", "조리", "자격", "용접", "부동산", "경매", "회계", "세무", "전산", "항공", "승무", "애견", "패션", "인테리어", "건축", "목공", "커피", "소믈리에", "바텐더", "네일", "왁싱", "메이크업", "헤어", "상담", "심리", "독서지도", "직업"]),
    ("외국어·국제화", ["영어", "어학", "외국어", "중국어", "일본어", "회화", "토익", "토플", "텝스", "오픽", "중국", "일본", "제2외국어", "외국"]),
    ("영어·수학", ["수학", "영수", "과학", "물리", "화학", "생물", "지구과학"]),
    ("입시·보습", ["보습", "입시", "검정", "논술", "국어", "사회", "독서실", "종합", "학습", "진학", "내신"]),
]


def s(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def parse_tuition(text: str) -> list[tuple[str, int]]:
    out = []
    if not text:
        return out
    for label, amt in TUITION_RE.findall(text):
        label = label.strip()
        val = int(amt.replace(",", ""))
        # 1원·999원 같은 입력 오류(원문 오기)와 5천만원 초과 오류값은 버린다.
        if 1000 <= val <= 50_000_000:
            out.append((label, val))
    return out


def categorize(realm: str, course: str, name: str) -> str:
    blob = f"{realm} {course} {name}"
    if realm in ("정보",):
        return "코딩·컴퓨터"
    if realm in ("예능(대)", "기예(대)"):
        return "예체능"
    if realm == "직업기술":
        return "직업·자격"
    if realm == "국제화":
        return "외국어·국제화"
    for cat, kws in CATEGORY_RULES:
        if any(k in blob for k in kws):
            return cat
    if realm in ("입시.검정 및 보습", "종합(대)", "인문사회(대)", "독서실"):
        return "입시·보습"
    return "기타"


def extract_dong(addr: str) -> str:
    """주소 괄호 안(예: '(대치동, ...)') 이나 주소 토큰에서 동네 이름을 뽑는다."""
    if not addr:
        return ""
    for grp in re.findall(r"\(([^)]*)\)", addr):
        for tok in re.split(r"[,\s]+", grp):
            tok = tok.strip()
            if re.fullmatch(r"[가-힣0-9]+(동|가|읍|면)", tok):
                return tok
    toks = addr.replace(",", " ").split()
    for tok in reversed(toks):
        if re.fullmatch(r"[가-힣0-9]+(동|가|읍|면)", tok):
            return tok
    return ""


SIDO_TOKENS = {
    "서울특별시", "서울", "부산광역시", "부산", "대구광역시", "대구", "인천광역시", "인천",
    "광주광역시", "광주", "대전광역시", "대전", "울산광역시", "울산", "세종특별자치시", "세종",
    "경기도", "강원특별자치도", "강원도", "충청북도", "충청남도", "전북특별자치도", "전라북도",
    "전라남도", "경상북도", "경상남도", "제주특별자치도", "제주도", "전남광주통합특별시",
}


def normalize_sigungu(sido: str, sigungu: str, addr: str) -> str:
    g = s(sigungu)
    if g == "창원시(폐지)":
        return "창원시"
    if sido == "충청북도" and g in ("흥덕구", "상당구", "서원구", "청원구"):
        return "청주시"
    if g:
        return g
    toks = addr.replace(",", " ").split()
    for i, tok in enumerate(toks):
        if tok in SIDO_TOKENS or i == 0:
            continue
        if re.fullmatch(r"[가-힣]+(시|군|구)", tok):
            # 경기도·경상남도·경상북도·충청북도는 '시' 단위(예: 수원시, 창원시, 경주시, 청주시)로 통일
            if sido in ("경기도", "경상남도", "경상북도", "충청북도") and tok.endswith("구"):
                continue
            return tok
    return "기타"


# 옛 행정구역 명칭 → 현행 표준 명칭 (2026-12-22 검수 #19)
#  - 충청남도 연기군은 2012년 세종특별자치시로 편입
#  - 경상북도 군위군은 2023년 대구광역시로 편입
OLD_REGION_MAP = {
    ("충청남도", "연기군"): ("세종특별자치시", "세종특별자치시"),
    ("경상북도", "군위군"): ("대구광역시", "군위군"),
}


def normalize_region_pair(sido: str, sigungu: str) -> tuple[str, str]:
    """(시·도, 시·군·구) 옛 명칭을 현행 명칭으로 통일한다."""
    return OLD_REGION_MAP.get((s(sido), s(sigungu)), (sido, sigungu))


def norm_name(text: str) -> str:
    return pd.norm_key(text)


def addr_sig(addr: str) -> str:
    return pd._addr_sig(addr)


def phone_sig(phone: str) -> str:
    return pd._phone_sig(phone)


def load_keris_index() -> dict:
    """한국교육학술정보원 전국 CSV(2026-04-30)를 (학원명, 도로명 시그니처) 색인으로 읽는다."""
    import csv

    paths = sorted(Path("data/raw").glob("한국교육학술정보원*.csv"))
    if not paths:
        return {}
    text = paths[0].read_bytes().decode("utf-8-sig", errors="replace")
    rows = csv.reader(text.splitlines())
    try:
        next(rows)
    except StopIteration:
        return {}
    idx = {}
    for r in rows:
        if len(r) < 9 or not r[3].strip():
            continue
        key = (norm_name(r[3]), addr_sig(r[6]))
        if key[1]:
            idx.setdefault(key, r)
    return idx


def load_regional(refresh: bool = False) -> list[dict]:
    """data/raw 의 파일데이터를 읽어 학원 단위로 집계한 목록을 돌려준다(캐시 사용)."""
    if REGION_CACHE.exists() and not refresh:
        cache = json.loads(REGION_CACHE.read_text(encoding="utf-8"))
        return cache["items"]
    t0 = time.time()
    items, stats = pd.build_regional_summaries()
    for it in items:
        srcs = it.get("sources") or [it.get("source", "")]
        best = min(srcs, key=lambda k: PRIORITY_RANK.get(k, 99))
        it["source"] = best
        it["source_label"] = pd.SOURCE_LABELS.get(best, best)
    cache = {
        "built_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stats": stats,
        "items": items,
    }
    REGION_CACHE.parent.mkdir(parents=True, exist_ok=True)
    REGION_CACHE.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"  regional cache built in {time.time() - t0:.1f}s", flush=True)
    return items


def match_regional(neis_records: list[dict], regional: list[dict]) -> tuple[dict[str, dict], dict]:
    """NEIS 학원별로 가장 잘 맞는 지역 파일데이터 학원을 찾는다."""
    idx = defaultdict(list)
    for it in regional:
        idx[norm_name(it["name"])].append(it)

    matched: dict[str, dict] = {}
    for rec in neis_records:
        cands = idx.get(rec["_name_k"], [])
        if not cands:
            continue
        best, best_score = None, -1
        for c in cands:
            score = 0
            if rec["_addr_sig"] and c["addr"] and addr_sig(c["addr"]) == rec["_addr_sig"]:
                score += 4
            if rec["_phone_sig"] and c["phone"] and phone_sig(c["phone"]) == rec["_phone_sig"]:
                score += 3
            if rec["sigungu"] and rec["sigungu"] in c["addr"]:
                score += 1
            if rec["_sido_short"] and rec["_sido_short"] in c["addr"]:
                score += 1
            # 같은 이름 후보가 여러 개면 점수 높은 쪽, 동점이면 우선순위 출처
            rank = -PRIORITY_RANK.get(c["source"], 99)
            if (score, rank) > (best_score, -1 if best is None else -PRIORITY_RANK.get(best["source"], 99)):
                best, best_score = c, score
        if best is not None and (best_score >= 1 or len(cands) == 1):
            matched[rec["id"]] = best
    return matched, {"indexed": len(idx)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-cache", action="store_true")
    ap.add_argument("--eval", action="store_true")
    args = ap.parse_args()

    if not NEIS_PATH.exists():
        sys.exit(f"{NEIS_PATH} 가 없습니다. 먼저 scripts/fetch_academies.py 를 실행하세요.")
    neis_raw = json.loads(NEIS_PATH.read_text(encoding="utf-8"))
    print(f"NEIS 원본: {len(neis_raw):,}건")

    neis = []
    for r in neis_raw:
        addr = s(r.get("addr"))
        sido = s(r.get("sido"))
        sigungu = normalize_sigungu(sido, r.get("sigungu", ""), addr)
        sido, sigungu = normalize_region_pair(sido, sigungu)
        tlist = parse_tuition(s(r.get("tuition_raw", "")))
        neis.append(
            {
                "id": r["id"],
                "name": s(r["name"]),
                "type": s(r.get("inst")) or "학원",
                "sido": sido,
                "sigungu": sigungu,
                "dong": extract_dong(addr),
                "addr": addr,
                "phone": s(r.get("phone")),
                "realm": s(r.get("realm")),
                "course": s(r.get("course")),
                "capacity": int(r.get("capacity") or 0),
                "tlist": tlist,
                "status": s(r.get("status")),
                "upd": s(r.get("load")),
                "_name_k": norm_name(r["name"]),
                "_addr_sig": addr_sig(addr),
                "_phone_sig": phone_sig(r.get("phone", "")),
                "_sido_short": sido.replace("특별시", "").replace("광역시", "").replace("특별자치도", "").replace("특별자치시", "").replace("도", ""),
            }
        )
    print("NEIS 정규화 완료. 시군구:", len({(x["sido"], x["sigungu"]) for x in neis}))

    regional = load_regional(refresh=args.refresh_cache)
    print(f"지역 파일데이터 학원 단위: {len(regional):,}건")

    matched, _ = match_regional(neis, regional)
    print(f"NEIS-지역 매칭: {len(matched):,} / {len(neis):,} ({len(matched) / len(neis) * 100:.1f}%)")

    # 지역 파일데이터 안에서 쓰이지 않은 학원(폐원·개명 등) 비율
    used = {id(v) for v in matched.values()}
    unmatched_regional = [it for it in regional if id(it) not in used]
    print(f"지역 데이터 중 NEIS 미매칭: {len(unmatched_regional):,}")

    unmatched_by_src = Counter(it["source"] for it in unmatched_regional)
    for k, v in unmatched_by_src.most_common(15):
        tot = sum(1 for it in regional if it["source"] == k)
        print(f"   {pd.SOURCE_LABELS.get(k, k):28s} {v:6,d} / {tot:6,d}")

    if args.eval:
        return

    # ---- 병합 레코드 생성 ----
    keris = load_keris_index()
    keris_filled = Counter()
    records = []
    for rec in neis:
        m = matched.get(rec["id"])
        kr = keris.get((rec["_name_k"], rec["_addr_sig"])) if keris else None
        tlist = rec["tlist"]
        tsrc = "NEIS" if tlist else ""
        if not tlist and m and m["has_tuition"]:
            tlist = []
            for lab in m["tuition_labels"]:
                if ":" in lab:
                    lbl, amt = lab.rsplit(":", 1)
                    try:
                        amt = int(amt)
                    except ValueError:
                        continue
                    if 1000 <= amt <= 50_000_000:
                        tlist.append((lbl.strip(), amt))
            tsrc = m["source_label"]
        amts = [a for _, a in tlist if a > 0]
        tmin = min(amts) if amts else 0
        tmax = max(amts) if amts else 0
        # 화면용 과정 목록 (적은 금액 순, 최대 15개)
        pairs = sorted({(lbl, amt) for lbl, amt in tlist if amt > 0}, key=lambda x: (x[1], x[0]))[:15]

        phone = rec["phone"] or (m["phone"] if m else "") or ""
        capacity = rec["capacity"] or (m["capacity"] if m else 0) or 0
        course = rec["course"] or (m["course"] if m else "") or ""
        addr = rec["addr"] or (m["addr"] if m else "") or ""
        if kr is not None:
            if not phone and kr[7].strip():
                phone = s(kr[7])
                keris_filled["phone"] += 1
            if not capacity:
                cap_k = pd.parse_int(kr[8])
                if cap_k:
                    capacity = cap_k
                    keris_filled["capacity"] += 1
            if not course and kr[5].strip():
                course = s(kr[5])
                keris_filled["course"] += 1
        records.append(
            {
                "id": rec["id"],
                "name": rec["name"],
                "type": rec["type"],
                "sido": rec["sido"],
                "sigungu": rec["sigungu"],
                "dong": rec["dong"],
                "addr": addr,
                "phone": phone,
                "cat": categorize(rec["realm"], course, rec["name"]),
                "realm": rec["realm"],
                "course": course,
                "cap": capacity,
                "tmin": tmin,
                "tmax": tmax,
                "t": [[l, a] for l, a in pairs],
                "tsrc": tsrc,
                "status": rec["status"],
                "upd": rec["upd"],
            }
        )

    records.sort(key=lambda x: (x["sido"], x["sigungu"], x["name"], x["id"]))

    OUT_PATH.write_text(json.dumps(records, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    with gzip.open(OUT_GZ_PATH, "wt", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, separators=(",", ":"))

    with_tuition = sum(1 for r in records if r["tmin"] > 0)
    regions = sorted({(r["sido"], r["sigungu"]) for r in records})
    meta = {
        "built_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_academies": len(records),
        "with_tuition": with_tuition,
        "tuition_rate": round(with_tuition / len(records) * 100, 1),
        "regions": len(regions),
        "sidos": len({s for s, _ in regions}),
        "types": dict(Counter(r["type"] for r in records)),
        "categories": dict(Counter(r["cat"] for r in records).most_common()),
        "by_sido": dict(Counter(r["sido"] for r in records)),
        "tuition_sources": dict(Counter(r["tsrc"] for r in records if r["tmin"] > 0).most_common()),
        "neis_raw": len(neis_raw),
        "matched_regional": len(matched),
        "keris_enriched": dict(keris_filled),
        "keris_index": len(keris),
        "catalog": "한국교육학술정보원_전국 교육 학원 및 체육시설 현황(2026-04-30) + 교육청 최신 파일데이터 + NEIS 실시간 교습비",
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("total_academies", "with_tuition", "tuition_rate", "regions", "types", "tuition_sources")}, ensure_ascii=False, indent=2))
    print(f"저장: {OUT_PATH} ({OUT_PATH.stat().st_size / 1e6:.1f}MB), {OUT_GZ_PATH} ({OUT_GZ_PATH.stat().st_size / 1e6:.1f}MB)")


if __name__ == "__main__":
    main()
