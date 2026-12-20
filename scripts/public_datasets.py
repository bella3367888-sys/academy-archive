#!/usr/bin/env python3
"""교육청 파일데이터(공공데이터포털·교육청 게시판) 공통 파서.

`data/raw/` 에 내려받아 둔 CSV·XLSX·XLS 파일들을 한 번에 읽어
"학원(교습소) 1곳 = 1개" 단위로 정규화·집계한다.

파일마다 열 이름과 머리글 위치가 달라서, 머리글 행을 스스로 찾아낸 뒤
열 이름 키워드로 값을 뽑는다. 메모리를 아끼려고 파일·시트를 하나씩
읽어 바로 학원 단위 그룹에 합친다.

사용법
  python3 scripts/public_datasets.py            # 출처별 집계 현황 출력
"""
from __future__ import annotations

import csv
import re
import statistics
from collections import defaultdict
from pathlib import Path

RAW_DIR = Path("data/raw")


def s(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip()


def norm_key(text: str) -> str:
    """비교용 문자열: 공백·괄호·문장부호 제거, 소문자화."""
    return re.sub(r"[^0-9a-zA-Z가-힣]", "", text or "").lower()


def parse_int(v) -> int:
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        try:
            return int(v)
        except (ValueError, OverflowError):
            return 0
    t = re.sub(r"[^\d]", "", str(v))
    if not t:
        return 0
    try:
        return int(t)
    except ValueError:
        return 0


# 파일 이름(접두 숫자) → 출처 표시명
SOURCE_LABELS = {
    "15015227": "부산광역시교육청",
    "15005177": "대구광역시교육청(서부)",
    "15015190": "대구광역시교육청(남부)",
    "15015504": "대구광역시교육청(동부)",
    "15045144": "대구광역시교육청(달성)",
    "15053529": "대구광역시교육청(군위)",
    "15053240": "경상북도교육청(문경)",
    "15053372": "전북특별자치도교육청",
    "15053373": "전북특별자치도교육청",
    "15106705": "강원특별자치도교육청",
    "15029550": "강원특별자치도교육청",
    "15124486": "제주특별자치도교육청",
    "3044494": "제주특별자치도교육청",
    "15048352": "경상북도교육청",
    "15048353": "경상북도교육청",
    "15126454": "전남광주통합특별시교육청(전남)",
    "15095323": "전남광주통합특별시교육청(광주)",
    "15023653": "경상남도교육청",
    "15015298": "충청남도교육청",
    "15016662": "대구광역시교육청",
    "3044325": "경기도교육청",
    "15126426": "울산광역시교육청",
    "15053961": "인천광역시교육청(동부)",
    "15053960": "인천광역시교육청(동부)",
    "15126367": "충청북도교육청",
    "15029333": "대전광역시교육청",
    "seoul": "서울특별시교육청",
    "keris": "한국교육학술정보원",
}

HEADER_KEYS = ("학원명", "교습소명", "기관명")


def _clean_header(h) -> str:
    t = s(h).replace("\n", " ").replace("\t", " ")
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"\(원\)$|\(명\)$|\(분\)$|\(개월\)$", "", t)
    return t


def _pick(headers: list[str], *candidates: str, contains: bool = False) -> str | None:
    for cand in candidates:
        for h in headers:
            if h == cand:
                return h
    if contains:
        for cand in candidates:
            for h in headers:
                if cand in h:
                    return h
    return None


def _detect_header(rows: list[list]) -> tuple[int | None, dict]:
    """머리글 행을 찾아 {역할: 열인덱스} 를 돌려준다."""
    for i, row in enumerate(rows[:20]):
        cells = [_clean_header(c) for c in row]
        joined = "".join(cells)
        if any(k in joined for k in HEADER_KEYS) and (
            any("주소" in c or "위치" in c for c in cells) or any("전화번호" in c for c in cells)
        ):
            headers = cells

            def find(*names, contains=False):
                h = _pick(headers, *names, contains=contains)
                return headers.index(h) if h is not None else None

            idx: dict[str, int | None] = {}
            idx["name"] = find("학원명", "교습소명", "기관명", "학원·교습소명")
            idx["addr"] = find("도로명주소", "학원주소", "교습소주소", "대표주소", "주소", "위치")
            idx["phone"] = find("전화번호", "대표자전화번호")
            idx["realm"] = find("분야구분", "분야명", "분야", "교습계열명", "교습계열")
            idx["course"] = find("교습과정명", "교습과정", "교육과정")
            idx["subject"] = find("교습과목(반)", "교습과목", "교육과목명(반)", "교습과목(반)", contains=True)
            idx["capacity"] = find("정원", "정원합계", "총정원", "정원(명)")
            idx["tuition"] = find("교습비")
            idx["total_tuition"] = find("총교습비")
            idx["status"] = find("등록상태명", "등록상태")
            idx["type"] = find("학원종류", "기관종류", "학원종류구분")
            idx["region"] = find("지역", "행정구역", "시군구")
            return i, idx
    return None, {}


def _iter_csv_rows(path: Path):
    raw = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    yield from csv.reader(text.splitlines())


def _rows_to_records(sheet_rows: list[list], source: str, hint: str = "") -> list[dict]:
    h_i, idx = _detect_header(sheet_rows[:20])
    if h_i is None or idx.get("name") is None:
        return []
    out = []
    for row in sheet_rows[h_i + 1 :]:
        if not row:
            continue

        def get(role):
            j = idx.get(role)
            if j is None or j >= len(row):
                return ""
            return s(row[j])

        name = get("name")
        if not name or name in ("학원명", "교습소명", "기관명", "합계", "총계"):
            continue
        if re.fullmatch(r"[\d.\-]+", name):
            continue
        tui = parse_int(get("tuition"))
        total = parse_int(get("total_tuition"))
        amount = tui if tui > 0 else total
        out.append(
            {
                "source": source,
                "sheet": hint,
                "name": name,
                "addr": get("addr"),
                "phone": get("phone"),
                "realm": get("realm"),
                "course": get("course"),
                "subject": get("subject"),
                "capacity": parse_int(get("capacity")),
                "tuition": amount,
                "tuition_kind": "월" if tui > 0 else ("총" if total > 0 else ""),
                "status": get("status"),
                "type": get("type"),
                "region": get("region"),
            }
        )
    return out


# ---------------------------------------------------------------------------
# 학원 단위 집계
# ---------------------------------------------------------------------------
def _addr_sig(addr: str) -> str:
    """도로명 대표 시그니처: 도로명 + 건물번호 (예: 선릉로62길27)."""
    t = s(addr)
    toks = t.replace(",", " ").split()
    for i, tok in enumerate(toks):
        if re.search(r"(로|길)\d*[가-힣0-9]*$", tok) and i + 1 < len(toks) and re.match(r"\d", toks[i + 1]):
            road = norm_key(tok)
            num = re.match(r"(\d+)", toks[i + 1])
            return road + (num.group(1) if num else "")
    return ""


def _phone_sig(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    return d if len(d) >= 8 else ""


def _new_group(r: dict) -> dict:
    return {
        "name": r["name"],
        "addr": "",
        "phone": "",
        "realm": r["realm"],
        "courses": [],
        "capacity": 0,
        "status": r["status"],
        "type": r["type"],
        "tuitions": [],
        "tuition_kind": r["tuition_kind"],
        "sources": set(),
    }


def _merge_row(group: dict, r: dict) -> None:
    if r["addr"] and len(r["addr"]) > len(group["addr"]):
        group["addr"] = r["addr"]
    if r["phone"] and not group["phone"]:
        group["phone"] = r["phone"]
    if r["realm"] and not group["realm"]:
        group["realm"] = r["realm"]
    if r["course"] and r["course"] not in group["courses"]:
        if len(group["courses"]) < 5:
            group["courses"].append(r["course"])
    label = (r["subject"] or r["course"] or "").strip()
    if 1000 <= r["tuition"] <= 50_000_000:
        group["tuitions"].append((label, r["tuition"]))
    group["capacity"] = max(group["capacity"], r["capacity"] or 0)
    if r["status"] and not group["status"]:
        group["status"] = r["status"]
    group["sources"].add(r["source"])


def summarize_group(g: dict) -> dict:
    amts = [a for _, a in g["tuitions"] if a > 0]
    labels = []
    seen = set()
    for label, amt in g["tuitions"]:
        key = (label, amt)
        if key in seen:
            continue
        seen.add(key)
        if label:
            labels.append(f"{label}:{amt}")
        if len(labels) >= 15:
            break
    return {
        "name": g["name"],
        "addr": g["addr"],
        "phone": g["phone"],
        "realm": g["realm"],
        "course": ", ".join(g["courses"][:3]),
        "capacity": g["capacity"],
        "status": g["status"],
        "type": g["type"],
        "tuition_min": min(amts) if amts else 0,
        "tuition_max": max(amts) if amts else 0,
        "tuition_median": int(statistics.median(amts)) if amts else 0,
        "tuition_labels": labels,
        "has_tuition": bool(amts),
    }


class GroupCollector:
    """레코드를 학원 단위 그룹에 차례로 합친다."""

    def __init__(self):
        self.groups: dict[tuple, dict] = {}

    def add_records(self, records: list[dict]) -> int:
        n = 0
        for r in records:
            name_k = norm_key(r["name"])
            if not name_k:
                continue
            a_sig = _addr_sig(r["addr"])
            p_sig = _phone_sig(r["phone"])
            key = (name_k, a_sig or p_sig or norm_key(r.get("region", "")) or "x")
            g = self.groups.get(key)
            if g is None:
                g = _new_group(r)
                self.groups[key] = g
            _merge_row(g, r)
            n += 1
        return n

    def summaries(self) -> list[dict]:
        return self.groups.values()


def build_regional_summaries(raw_dir: Path = RAW_DIR):
    """data/raw 전체를 파일·시트 단위로 읽어 학원 단위 요약 목록을 만든다."""
    col = GroupCollector()
    stats = []

    def finish_source(key: str, rows_count: int) -> None:
        stats.append({"key": key, "label": SOURCE_LABELS.get(key, key), "rows": rows_count})

    # CSV
    for p in sorted(raw_dir.glob("*.csv")):
        if p.name.startswith("한국교육학술정보원"):
            continue
        m = re.match(r"(\d+)__", p.name)
        if not m:
            continue
        key = m.group(1)
        recs = _rows_to_records(list(_iter_csv_rows(p)), key, p.name)
        col.add_records(recs)
        finish_source(key, len(recs))

    # XLSX
    import openpyxl

    for p in sorted(raw_dir.glob("*.xlsx")):
        m = re.match(r"(\d+)__", p.name)
        if not m:
            continue
        key = m.group(1)
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        try:
            total = 0
            for ws in wb.worksheets:
                rows = [list(r) for r in ws.iter_rows(values_only=True)]
                recs = _rows_to_records(rows, key, ws.title)
                total += col.add_records(recs)
                del rows, recs
            finish_source(key, total)
        finally:
            wb.close()

    # 서울특별시교육청 .xls 게시판 첨부
    seoul_dir = raw_dir / "seoul"
    if seoul_dir.exists():
        import xlrd

        total = 0
        for p in sorted(seoul_dir.glob("*.xls")):
            wb = xlrd.open_workbook(str(p), on_demand=True)
            try:
                for name in wb.sheet_names():
                    ws = wb.sheet_by_name(name)
                    rows = [[ws.cell_value(r, c) for c in range(ws.ncols)] for r in range(ws.nrows)]
                    recs = _rows_to_records(rows, "seoul", f"{p.name}:{name}")
                    total += col.add_records(recs)
                    wb.unload_sheet(name)
                    del rows, recs
            finally:
                wb.release_resources()
        finish_source("seoul", total)

    # 출처 표시는 그룹이 가진 source 들 중 하나(대표)로 (최신 출처 우선은 build_dataset 에서 고른다)
    out = []
    for g in col.groups.values():
        summ = summarize_group(g)
        srcs = sorted(g["sources"])
        summ["source"] = srcs[0] if srcs else ""
        summ["source_label"] = SOURCE_LABELS.get(summ["source"], summ["source"])
        summ["sources"] = srcs
        out.append(summ)
    return out, stats


if __name__ == "__main__":
    items, stats = build_regional_summaries()
    for st in stats:
        k = st["key"]
        mine = [it for it in items if k in it.get("sources", [it["source"]])]
        print(f"{k:10s} {st['label']:28s} rows={st['rows']:7,d} academies={len(mine):6,d} tuition={sum(1 for it in mine if it['has_tuition']):6,d}")
    print(f"TOTAL groups={len(items):,d} with_tuition={sum(1 for it in items if it['has_tuition']):,d}")
