# -*- coding: utf-8 -*-
"""우리동네좋은학원 정적 빌드(dist/) 회귀 테스트.

빌드 후 `pytest -q` 로 돌린다. 네트워크·브라우저 없이 dist 산출물과 인덱스 계약을 검증한다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
BRAND = "우리동네좋은학원"
MANIFEST_NAME = "우리동네좋은학원 — 전국 학원·교습소 교습비 비교"


@pytest.fixture(scope="module")
def index_html() -> str:
    return (DIST / "index.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def search_index() -> dict:
    return json.loads((DIST / "data" / "search_index.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((DIST / "manifest.webmanifest").read_text(encoding="utf-8"))


def test_build_present_and_within_pages_limit():
    files = [p for p in DIST.rglob("*") if p.is_file()]
    assert 470 <= len(files) <= 600, f"dist 파일 {len(files)}개"
    assert len(files) < 20000
    for name in ["index.html", "about.html", "privacy.html", "404.html", "sitemap.xml", "robots.txt",
                 "manifest.webmanifest", "css/site.css", "js/search.js", "js/app.js", "og-card.png",
                 "icon-192.png", "icon-512.png", "favicon.ico", "brand/jeonnampost-h.png"]:
        assert (DIST / name).exists(), name


def test_home_structure_and_brand(index_html):
    assert f"<title>{BRAND} |" in index_html
    assert '<meta property="og:site_name" content="우리동네좋은학원">' in index_html
    assert "우리 동네 좋은 학원" in index_html
    assert 'id="q"' in index_html and 'id="qd"' in index_html
    assert "data-locbar" in index_html
    assert "loc_region" not in index_html
    assert "/js/search.js?v=" in index_html and "/js/app.js?v=" in index_html
    assert "전남·광주 우선 지역" in index_html and 'id="priorityGrid"' in index_html
    assert "jeonnampost.kr" in index_html and "champ8@naver.com" in index_html
    assert "ACADEMY ARCHIVE" not in index_html.upper()
    assert "Academy Archive" not in index_html


def test_manifest_contract(manifest):
    assert manifest["name"] == MANIFEST_NAME
    assert manifest["short_name"] == "우리동네좋은학원"
    assert manifest["theme_color"] == "#1F5D45"
    assert manifest["display"] == "standalone"
    assert len(manifest["icons"]) == 4
    assert {i["purpose"] for i in manifest["icons"]} == {"any", "maskable"}


def test_search_index_contract(search_index):
    assert search_index["total"] == 138459
    assert len(search_index["regions"]) == 235
    assert len(search_index["keywords"]) >= 30
    assert len(search_index["dongs"]) >= 2000
    kws = {k["k"]: k for k in search_index["keywords"]}
    assert "수학" in kws and "피아노" in kws and "독서실" in kws
    assert kws["수학"]["total"] == sum(c for _, c in kws["수학"]["by"])
    # 옥암동은 목포시(전라남도)에만 있어야 한다
    mokpo_idx = next(i for i, r in enumerate(search_index["regions"]) if r["slug"] == "전라남도-목포시")
    assert search_index["dongs"]["옥암동"] == [[mokpo_idx, 144]]
    mokpo = search_index["regions"][mokpo_idx]
    assert mokpo["n"] == 504 and mokpo["dongs"][0] == ["옥암동", 144]
    assert {"slug", "sido", "sigungu", "n", "lat", "lng", "cats", "dongs"} <= set(mokpo)
    # 목포시 '수학' 개수는 키워드 인덱스와 지역 JSON에서 같은 기준(공백 분리 토큰 포함 검색)
    kw_mokpo = dict(kws["수학"]["by"]).get(mokpo_idx, 0)
    payload = json.loads((DIST / "data" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert payload["count"] == 504 and len(payload["items"]) == 504
    hay_hits = 0
    for it in payload["items"]:
        hay = " ".join([it[1], it[4], it[5], it[6], it[2], it[14]] + [p[0] for p in it[11]]).lower()
        if "수학" in hay:
            hay_hits += 1
    assert kw_mokpo == hay_hits and hay_hits > 0


def test_region_json_fields_and_flags():
    payload = json.loads((DIST / "data" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert len(payload["items"][0]) == 17  # id..realm, flags, med
    items = payload["items"]
    assert any("rd" in it[15] for it in items)          # 독서실 제외 필터용 플래그
    assert all(it[16] >= 0 for it in items)             # 과정별 중위 교습비
    assert any("elem" in it[15] for it in items) and any("art" in it[15] for it in items)


def test_all_region_pages_and_branding():
    region_dir = DIST / "region"
    pages = sorted(region_dir.glob("*.html"))
    assert len(pages) == 235
    problems = []
    for p in pages:
        text = p.read_text(encoding="utf-8")
        if f"| {BRAND}</title>" not in text:
            problems.append((p.name, "title"))
        if 'data-locbar data-loc-region=' not in text:
            problems.append((p.name, "locbar"))
        if 'id="detail"' not in text or "학원 상담 전 체크리스트 5가지" not in text:
            problems.append((p.name, "detail"))
        if 'chartcard' not in text or text.count('class="chart-row"') < 1:
            problems.append((p.name, "chart"))
        if text.count('class="schip"') != 6 or 'class="dchip' not in text:
            problems.append((p.name, "chips"))
        if "ACADEMY ARCHIVE" in text.upper() or "Academy Archive" in text:
            problems.append((p.name, "old-brand"))
        if "교습비 해석 안내" not in text or "일일권" not in text:
            problems.append((p.name, "guide"))
        if "map.naver.com" not in text or "map.kakao.com" not in text:
            problems.append((p.name, "map-links"))
    assert not problems, problems[:10]


def test_static_pages_and_sitemap():
    for name in ["about.html", "privacy.html", "404.html"]:
        text = (DIST / name).read_text(encoding="utf-8")
        assert f"| {BRAND}</title>" in text, name
        assert "ACADEMY ARCHIVE" not in text.upper() and "Academy Archive" not in text
        assert "jeonnampost.kr" in text and "champ8@naver.com" in text
    assert "localStorage" in (DIST / "privacy.html").read_text(encoding="utf-8")
    about = (DIST / "about.html").read_text(encoding="utf-8")
    for k in ["내 위치 기준", "분야별 교습비 시세", "학원 나란히 비교", "상담 메모", "독서실 일일권"]:
        assert k in about, k
    sitemap = (DIST / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>(.*?)</loc>", sitemap)
    assert len(locs) == 238  # 홈·about·privacy + 지역 235
    assert sum("/region/" in u for u in locs) == 235
    robots = (DIST / "robots.txt").read_text(encoding="utf-8")
    assert "Sitemap: https://" in robots


def test_no_old_brand_anywhere_in_html_and_manifest():
    bad = []
    for p in list(DIST.glob("*.html")) + list((DIST / "region").glob("*.html")) + [DIST / "manifest.webmanifest"]:
        t = p.read_text(encoding="utf-8")
        if "ACADEMY ARCHIVE" in t.upper() or "Academy Archive" in t:
            bad.append(str(p.relative_to(DIST)))
    assert not bad, bad[:10]
