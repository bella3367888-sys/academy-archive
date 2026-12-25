# -*- coding: utf-8 -*-
"""Phase 3 모눈 공책 학군 매거진 리디자인 계약 테스트.

빌드 후 `pytest -q` 로 돌린다. 네트워크·브라우저 없이 dist 산출물과 CSS/JS 계약을 검증한다.
  - 스쿨 블루 #1D4ED8 · 노트 옐로우 #F59E0B · 스쿨존 코랄 #FB7185 · 배경 #FFFDF7 + 24px 모눈
  - 제목 Gowun Dodum(font-display:swap, preconnect) + 본문 Pretendard + tabular-nums
  - 인덱스/포스트잇 탭형 카드 (radius 12px · box-shadow 0 3px 0 #E5E7EB · 과목별 idx-tab)
  - 열린 책/학사모 SVG 로고 · 히어로 북일러스트 SVG (<text> 0개)
  - 대상 연령 탭 4종 · 지역/동별 탭 + 과목별 평균 대비 교습비 막대 피드 · 돌봄·도서관·스쿨존 스트립
  - 모바일: 연령대 칩 sticky(--hdrtop) · 교습비 월 총액/시간당 단가 원클릭 토글
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
BRAND = "우리동네좋은학원"


@pytest.fixture(scope="module")
def index_html() -> str:
    return (DIST / "index.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def css() -> str:
    return (DIST / "css" / "site.css").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def feed() -> dict:
    return json.loads((DIST / "data" / "tuition_feed.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def mokpo_html() -> str:
    return (DIST / "region" / "전라남도-목포시.html").read_text(encoding="utf-8")


def test_palette_tokens_and_notebook_grid(css):
    assert "--blue:#1D4ED8" in css
    assert "--yellow:#F59E0B" in css
    assert "--coral:#FB7185" in css
    assert "--bg:#FFFDF7" in css
    # 24px 모눈 패턴
    assert "background-size:24px 24px" in css
    assert "linear-gradient(rgba(29,78,216,.055) 1px,transparent 1px)" in css
    # 포스트잇 탭형 카드: radius 12px + 하단 입체 보더
    assert "box-shadow:0 3px 0 #E5E7EB" in css
    assert re.search(r"\.ac-card\{[^}]*border-radius:12px", css)
    # 과목별 컬러 인덱스 라벨 (수학=파랑, 영어=주황, 예체능=민트)
    assert ".idx-math{background:#1D4ED8" in css
    assert ".idx-eng{background:#F59E0B" in css
    assert ".idx-art{background:#10B981" in css
    assert ".idx-tab{" in css and ".ac-card>.idx-tab" in css
    # 카드 폭 radius 12px + 가격 tabular-nums (SITE_CSS 의 body/num 규칙 유지)
    assert "tabular-nums" in css
    # 테마 블록이 공통 스타일 뒤에 덧입혀 변수·카드 톤을 교체한다
    assert "NOTEBOOK THEME" in css
    assert "--navy:#1D4ED8" in css
    assert "--amber:#F59E0B" in css
    assert css.rfind("--blue:#1D4ED8") > css.find("--navy:#1E3A5F")


def test_fonts_gowun_dodum_swap_and_preconnect(index_html):
    assert 'rel="preconnect" href="https://fonts.googleapis.com"' in index_html
    assert 'rel="preconnect" href="https://fonts.gstatic.com" crossorigin' in index_html
    assert "fonts.googleapis.com/css2?family=Gowun+Dodum&display=swap" in index_html
    assert "pretendardvariable-dynamic-subset.min.css" in index_html
    assert '<meta name="theme-color" content="#1D4ED8">' in index_html


def test_logo_svg_and_hero_illustration_without_text(index_html):
    m = re.search(r'<svg class="logo-svg".*?</svg>', index_html, re.S)
    assert m, "헤더 로고 SVG 없음"
    logo = m.group(0)
    assert "<text" not in logo and "tspan" not in logo
    assert "1D4ED8" in logo and "FCD34D" in logo  # 책+학사모
    hero = (DIST / "brand" / "hero-notebook.svg").read_text(encoding="utf-8")
    assert "<text" not in hero and "<tspan" not in hero
    assert not re.search(r"[\uac00-\ud7a3]", hero), "히어로 일러스트 SVG 안에 한글이 남으면 안 된다"
    assert "/brand/hero-notebook.svg" in index_html
    assert 'class="hero nb-hero"' in index_html
    # SVG 가 텍스트가 아닌 벡터(경량)인지
    assert (DIST / "brand" / "hero-notebook.svg").stat().st_size < 30_000


def test_age_tabs_on_home_and_region(index_html, mokpo_html):
    for label in ["영유아·유치원", "초등", "중·고등", "예체능·어학"]:
        assert label in index_html, label
        assert label in mokpo_html, label
    assert 'class="age-tabs feed-age-tabs"' in index_html
    assert index_html.count('class="age-tab"') == 4
    assert 'class="age-tabs page-age-tabs"' in mokpo_html
    assert mokpo_html.count('class="age-tab"') == 4
    # 모바일 short 라벨(유·초·중·고)
    for short in ['<span class="ag-short">유</span>', '<span class="ag-short">초</span>',
                  '<span class="ag-short">중·고</span>', '<span class="ag-short">예·어</span>']:
        assert short in index_html, short


def test_tuition_feed_home_ssr_and_data(index_html, feed):
    assert 'id="tuitionFeed"' in index_html
    assert 'id="feedBars"' in index_html and 'id="feedMeta"' in index_html
    assert 'class="rtabs"' in index_html and 'class="dtabs"' in index_html
    assert index_html.count('class="rtab') >= 30  # 전남·광주 27 + 대표 6
    assert 'class="dtab on"' in index_html and "옥암동" in index_html
    # 서버 렌더 초기 막대: 목포시 · 전체 연령 · 전체 동네
    assert index_html.count('class="sb-row"') >= 5
    assert 'class="sb-track"' in index_html and "전국 평균" in index_html
    # 데이터 계약
    assert feed["updated"] and len(feed["subjects"]) == 7 and len(feed["ages"]) == 5
    assert [s[0] for s in feed["subjects"]] == ["math", "eng", "kor", "sci", "art", "code", "lang"]
    assert len(feed["regions"]) == 33
    r0 = feed["regions"][0]
    assert r0["slug"] == "전라남도-목포시" and r0["label"] == "목포시"
    assert r0["n"] == 504 and r0["wt"] == 472
    assert r0["dongs"][0] == ["옥암동", 144]
    assert r0["stats"]["all"]["전체"]["math"][0] > 0
    assert r0["stats"]["all"]["전체"]["math"][1] == 230000  # 중위 교습비
    assert feed["national"]["all"]["math"][1] == 250000
    for ag in ("infant", "elem", "midhigh", "arts"):
        assert ag in r0["stats"] and r0["stats"][ag]["전체"], ag
        assert ag in feed["national"], ag
    # 피드 JSON 은 경량
    assert (DIST / "data" / "tuition_feed.json").stat().st_size < 400_000


def test_safety_strip_magazine(index_html):
    assert 'class="safety-strip"' in index_html
    strip = index_html[index_html.find('class="safety-strip"'):]
    strip = strip[:strip.find("</section>")]
    assert strip.count('class="mcard') == 3
    assert 'class="mcard care" href="/care/"' in strip
    assert 'class="mcard library" href="/library/"' in strip
    assert 'class="mcard safety" href="/safety/"' in strip
    assert "9,628" in strip and "3,627" in strip and "14,162" in strip
    assert "11,369" in strip and "31,171" in strip  # CCTV 설치 구역·대수
    for key in ("돌봄", "도서관", "스쿨존"):
        assert key in strip


def test_region_subject_chart_price_toggle_and_hourly_js(mokpo_html, css):
    assert 'class="card subjchart"' in mokpo_html
    sub = mokpo_html[mokpo_html.find("subjchart"):]
    assert 'class="sb-row"' in sub and "전국 평균" in sub
    assert 'class="idx-tab idx-math"' in sub
    # 교습비 표시 모드 토글
    assert 'class="price-mode"' in mokpo_html
    assert 'data-pm="month"' in mokpo_html and 'data-pm="hour"' in mokpo_html
    assert "시간당 단가" in mokpo_html and "월 총액" in mokpo_html
    # 상세 모달 시간당 환산 칸
    assert 'id="dHourly"' in mokpo_html
    assert "시간당(환산)" in mokpo_html
    # JS: 과목 인덱스·시간당 환산·연령대 필터
    for k in ["subjectIdx", "hourlyInfo", "courseHourly", "wonRound", "aa_price_mode", "idx-tab idx-", "state.age", "page-age-tabs"]:
        assert k in mokpo_html, k
    for k in [".price-mode", ".sb-row", ".subjchart-tag", ".age-tab", ".feed-panel", ".sb-track"]:
        assert k in css, k


def test_region_charts_below_search_results_and_mobile_nowrap(mokpo_html, css):
    """2026-12-24: 학원 탭(지역 페이지) 검색 결과 목록 위로 · 두 차트 박스 아래로 + 모바일 꺾임 방지."""
    controls_i = mokpo_html.find('class="controls card"')
    list_i = mokpo_html.find('id="list"')
    more_i = mokpo_html.find('id="more"')
    subj_i = mokpo_html.find('class="card subjchart"')
    chart_i = mokpo_html.find('class="card chartcard"')
    assert 0 < controls_i < list_i < more_i < subj_i < chart_i
    assert subj_i < mokpo_html.find('학원 상담 전 체크리스트 5가지')
    assert 'class="subjchart-title"' in mokpo_html
    assert '.subjchart-title{white-space:nowrap}' in css
    assert re.search(r"\.subjchart-tag\{[^}]*white-space:nowrap", css)
    assert '.chart-lab .badge{white-space:nowrap}' in css
    assert "grid-template-columns:max-content minmax(44px,1fr) max-content" in css


def test_mobile_sticky_age_chips_and_switch_bar(css):
    assert "--hdrtop" in css
    assert ".ac-card>.idx-tab" in css
    assert re.search(r"@media\(max-width:760px\)\{[\s\S]*?\.age-tabs\{[\s\S]*?position:sticky;top:var\(--hdrtop,0px\)", css)
    # 모바일 하단 스티키 전환 바(6탭) 유지
    assert ".mnav{" in css and ".mnav a.on{" in css
    # 앱 공용 스크립트가 헤더 높이를 --hdrtop 으로 동기화
    app = (DIST / "js" / "app.js").read_text(encoding="utf-8")
    assert "--hdrtop" in app and "syncHeaderTop" in app


def test_existing_data_and_navigation_preserved(index_html):
    assert "138,459" in index_html
    si = json.loads((DIST / "data" / "search_index.json").read_text(encoding="utf-8"))
    assert si["total"] == 138459 and len(si["regions"]) == 233
    hub = json.loads((DIST / "data" / "search_hub.json").read_text(encoding="utf-8"))
    assert hub["totals"]["s"] == 12533 and hub["totals"]["k"] == 8111 and hub["totals"]["l"] == 3627
    assert hub["totals"]["d"] == 9628
    si_safety = json.loads((DIST / "data" / "safety_index.json").read_text(encoding="utf-8"))
    assert si_safety["zones"] == 14162 and si_safety["playgrounds"] == 85547
    assert si_safety["total"] == 14162 + 85547
    # 6탭 상단·하단 내비
    ptabs = index_html[index_html.find('class="ptabs"'):]
    ptabs = ptabs[:ptabs.find("</nav>")]
    assert ptabs.count("<a ") == 6
    mnav = index_html[index_html.find('class="mnav"'):]
    mnav = mnav[:mnav.find("</nav>")]
    assert mnav.count("<a ") == 6
    # 우리동네+ 교차 링크 (17개 포털 + 허브 · 전남포스트 분리) — 2026-12-23 fish·food 추가 반영
    for k in ["우리동네+", "hub.jeonnampost.kr", "xl-btn", "xl-panel"]:
        assert k in index_html, k
    assert "17개 사이트" in index_html and "전남포스트" not in index_html
