# -*- coding: utf-8 -*-
"""검수 [#52405] #19 회귀 방지 테스트 (우리동네좋은학원).

- 목포 페이지: 검색 결과 504곳과 '조건에 맞는 학원이 없습니다' 동시 노출 방지(empty 초기 숨김)
- 행정구역 옛 명칭 정리: 충청남도 연기군 → 세종특별자치시, 경상북도 군위군 → 대구광역시 군위군
- 도서관 합계 3,627 = 공공 1,452 + 작은 2,105 + 어린이 35 + 기타 35
- '17개 시·도교육청' 파일데이터 표기 정정(15개 교육청)
- '좋은학원는' → '좋은학원은'
- sitemap: /region/ 233개 포함, academy.jeonnampost.kr 단일 호스트
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def test_mokpo_empty_state_hidden_initially():
    html = (DIST / "region" / "전라남도-목포시.html").read_text(encoding="utf-8")
    assert 'id="resultCount">504<' in html
    m = re.search(r'<div class="empty" id="empty"([^>]*)>', html)
    assert m and "display:none" in m.group(1), "empty 상태는 처음부터 숨겨져 있어야 한다"
    # JS 도 빈 목록일 때 flex 로 보여 준다
    assert 'emptyEl.style.display = view.length ? "none" : "flex"' in html


def test_old_region_names_merged():
    names = {p.stem for p in (DIST / "region").glob("*.html")}
    assert "충청남도-연기군" not in names and "경상북도-군위군" not in names
    assert "세종특별자치시-세종특별자치시" in names and "대구광역시-군위군" in names
    idx = json.loads((DIST / "data" / "search_index.json").read_text(encoding="utf-8"))
    slugs = {r["slug"] for r in idx["regions"]}
    assert "충청남도-연기군" not in slugs and "경상북도-군위군" not in slugs
    assert len(idx["regions"]) == 233 and idx["total"] == 138459
    # 군위군(대구) 31곳 = 옛 경북 17 + 기존 대구 14
    assert any(r["slug"] == "대구광역시-군위군" and r["n"] == 31 for r in idx["regions"])
    assert any(r["slug"] == "세종특별자치시-세종특별자치시" and r["n"] == 1890 for r in idx["regions"])


def test_library_totals_include_other():
    html = (DIST / "library" / "index.html").read_text(encoding="utf-8")
    assert "전국 도서관 <b>3,627</b>곳" in html
    assert "공공 <b>1,452</b>" in html and "작은 <b>2,105</b>" in html
    assert "어린이 <b>35</b>" in html and "기타 <b>35</b>" in html
    for label, n in (("공공", 1452), ("작은", 2105), ("어린이", 35), ("기타", 35)):
        assert n > 0
    assert 1452 + 2105 + 35 + 35 == 3627


def test_education_office_wording_and_typo():
    home = (DIST / "index.html").read_text(encoding="utf-8")
    assert "15개 시·도교육청 공개 파일데이터" in home
    assert "17개 시·도교육청 공개 파일데이터" not in home
    about = (DIST / "about.html").read_text(encoding="utf-8")
    assert "우리동네좋은학원</strong>은" in about
    assert "좋은학원</strong>는" not in about
    assert "좋은학원는" not in about
    assert "15개 교육청" in about


def test_sitemap_region_and_host():
    sm = (DIST / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>(.*?)</loc>", sm)
    assert all(u.startswith("https://academy.jeonnampost.kr/") for u in locs)
    assert sum("/region/" in u for u in locs) == 233
    assert len(locs) == 1640
