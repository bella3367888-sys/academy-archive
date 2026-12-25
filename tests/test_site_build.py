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
MANIFEST_NAME = "우리동네좋은학원 — 전국 학원·학교·급식·유치원·도서관·돌봄·안전"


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
    assert 2500 <= len(files) <= 3600, f"dist 파일 {len(files)}개"
    assert len(files) < 20000
    for name in ["index.html", "about.html", "privacy.html", "404.html", "sitemap.xml", "robots.txt",
                 "manifest.webmanifest", "css/site.css", "js/search.js", "js/app.js", "js/picker.js", "og-card.png",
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
    assert manifest["theme_color"] == "#1D4ED8"
    assert manifest["display"] == "standalone"
    assert len(manifest["icons"]) == 4
    assert {i["purpose"] for i in manifest["icons"]} == {"any", "maskable"}


def test_search_index_contract(search_index):
    assert search_index["total"] == 138459
    assert len(search_index["regions"]) == 233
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
    assert len(pages) == 233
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
    assert len(locs) == 1640  # 홈·about·privacy + 학원 지역 235 + 탭 6개 + 탭별 지역 6×233
    assert sum("/region/" in u for u in locs) == 233
    for path in ("/care/", "/schools/", "/kids/", "/library/", "/care-sports/", "/safety/"):
        assert sum(path in u for u in locs) == 234, path
    robots = (DIST / "robots.txt").read_text(encoding="utf-8")
    assert "Sitemap: https://" in robots


def test_no_old_brand_anywhere_in_html_and_manifest():
    bad = []
    for p in list(DIST.glob("*.html")) + list((DIST / "region").glob("*.html")) + [DIST / "manifest.webmanifest"]:
        t = p.read_text(encoding="utf-8")
        if "ACADEMY ARCHIVE" in t.upper() or "Academy Archive" in t:
            bad.append(str(p.relative_to(DIST)))
    assert not bad, bad[:10]


# ---------------------------------------------------------------------------
# 5탭 통합 플랫폼 계약
# ---------------------------------------------------------------------------
def test_five_tab_navigation_everywhere(index_html):
    for href, label in [("/care/", "돌봄·아동센터"), ("/schools/", "학교·급식·학사"), ("/kids/", "유치원"), ("/library/", "도서관·열람실")]:
        assert f'href="{href}"' in index_html and label in index_html, label
    assert 'class="ptabs"' in index_html
    # 모바일 하단 6탭 = 플랫폼 6탭(안전 포함)
    mnav = index_html[index_html.find('class="mnav"'):]
    mnav = mnav[:mnav.find("</nav>")]
    assert mnav.count("<a ") == 6
    for label in ["학원", "돌봄", "학교", "유치원", "도서관", "안전"]:
        assert label in mnav, label
    # 상단 6탭 순서 == 하단 6탭 순서 (학교 → 학원 → 돌봄 → 안전 → 도서관 → 유치원)
    ptabs = index_html[index_html.find('class="ptabs"'):]
    ptabs = ptabs[:ptabs.find("</nav>")]
    top_hrefs = re.findall(r'href="([^"]+)"', ptabs)
    bot_hrefs = re.findall(r'href="([^"]+)"', mnav)
    assert top_hrefs == ["/schools/", "/", "/care/", "/safety/", "/library/", "/kids/"], top_hrefs
    assert bot_hrefs == top_hrefs, bot_hrefs
    # 학원 지역 페이지에도 5탭이 붙는다
    rp = (DIST / "region" / "전라남도-목포시.html").read_text(encoding="utf-8")
    assert 'class="ptabs"' in rp and 'class="mnav"' in rp
    assert "data-loc-base" in rp


def test_mobile_bottom_tabs_match_top_six_order_everywhere():
    """모든 탭 페이지에서 하단 모바일 6탭 순서가 상단 6탭 순서와 같아야 한다."""
    expected = ["/schools/", "/", "/care/", "/safety/", "/library/", "/kids/"]
    pages = [DIST / "index.html"] + [
        DIST / t / "index.html" for t in ("schools", "care", "safety", "library", "kids", "care-sports")
    ]
    for p in pages:
        html = p.read_text(encoding="utf-8")
        ptabs = html[html.find('class="ptabs"'):]
        ptabs = ptabs[:ptabs.find("</nav>")]
        mnav = html[html.find('class="mnav"'):]
        mnav = mnav[:mnav.find("</nav>")]
        top_hrefs = re.findall(r'href="([^"]+)"', ptabs)
        bot_hrefs = re.findall(r'href="([^"]+)"', mnav)
        assert top_hrefs == expected, (p, top_hrefs)
        assert bot_hrefs == expected, (p, bot_hrefs)
    for tab, name, datadir in [("care", "돌봄·아동센터", "dolbom"), ("schools", "학교·급식·학사", "schools"), ("kids", "유치원", "kids"),
                               ("library", "도서관·열람실", "library"), ("care-sports", "체육·돌봄", "care")]:
        idx = (DIST / tab / "index.html").read_text(encoding="utf-8")
        assert f"| {BRAND}</title>" in idx, tab
        assert 'class="ptabs"' in idx and 'class="mnav"' in idx
        assert "data-locbar" in idx
        pages = list((DIST / tab).glob("*.html"))
        assert len(pages) == 234, (tab, len(pages))  # index + 233 지역
        jsons = list((DIST / "data" / datadir).glob("*.json"))
        assert len(jsons) == 233, (tab, len(jsons))
    # 전남·광주 우선 지역 칩
    for tab in ("care", "schools", "kids", "library", "care-sports"):
        idx = (DIST / tab / "index.html").read_text(encoding="utf-8")
        assert 'id="priorityGrid"' in idx and "목포시" in idx, tab


def test_schools_data_contract():
    payload = json.loads((DIST / "data" / "schools" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert payload["count"] == len(payload["items"]) == 73
    assert payload["withMeal"] > 0 and payload["withSched"] > 0
    it = next(x for x in payload["items"] if x.get("m") and x.get("s"))
    # 급식: 날짜 키 → [[식사코드, kcal, [[요리, 알레르기], ...]], ...]
    day = sorted(it["m"].keys())[0]
    meal = it["m"][day][0]
    assert meal[0] in ("1", "2", "3") and len(meal[2]) >= 2
    assert any(d[1] for d in meal[2]), "알레르기 번호가 있는 요리가 있어야 한다"
    # 학사일정: [시작, 끝, 이름, 학년, 제외구분] 구간 압축
    for ev in it["s"]:
        assert len(ev) == 5 and len(ev[0]) == 8 and ev[1] >= ev[0] and ev[2] != "토요휴업일"
    # 전국 학교 수(전남·광주 포함)
    si = json.loads((DIST / "data" / "schools_index.json").read_text(encoding="utf-8"))
    assert si["total"] == 12533 and len(si["regions"]) == 233
    mokpo = next(r for r in si["regions"] if r["slug"] == "전라남도-목포시")
    assert mokpo["n"] == 73 and mokpo["elem"] > 0 and mokpo["meal"] > 0
    # 학교 페이지 마크업
    page = (DIST / "schools" / "전라남도-목포시.html").read_text(encoding="utf-8")
    for k in ['id="detail"', 'id="dMeals"', 'id="dSched"', "알레르기", "학사일정", "/data/schools/", 'data-loc-base="/schools/"']:
        assert k in page, k


def test_schools_upgrade_contract():
    """학교 탭 풀세트 — 학급·학과·시간표·학교알리미 공시·알레르기 체크·D-day 계약."""
    payload = json.loads((DIST / "data" / "schools" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    items = payload["items"]
    with_cls = [x for x in items if x.get("cls")]
    assert len(with_cls) >= 60
    assert any(x["cls"].get("n", 0) > 0 and x["cls"].get("g") for x in with_cls)
    with_mj = [x for x in items if x.get("mj")]
    assert len(with_mj) >= 10 and all(isinstance(p, list) and len(p) == 2 for x in with_mj for p in x["mj"])
    with_tt = [x for x in items if x.get("tt")]
    assert len(with_tt) >= 50
    tt = with_tt[0]["tt"]
    assert tt.get("g") and payload.get("ttFrom") and payload.get("ttTo")
    g0 = next(iter(tt["g"].values()))
    assert g0.get("c") and any(isinstance(v, list) and v and isinstance(v[0], str) for v in g0["d"].values())
    with_si = [x for x in items if x.get("si")]
    assert len(with_si) >= 60
    si = next(x["si"] for x in with_si if x["si"].get("st") and x["si"].get("tc"))
    assert len(si["st"]) == 5 and si["tc"]["t"] > 0 and si["tc"]["by"]
    assert any({"cl", "af", "ml", "ls"} <= set(x["si"]) for x in with_si)
    # 전국 커버리지 (지역별 인덱스)
    si_idx = json.loads((DIST / "data" / "schools_index.json").read_text(encoding="utf-8"))
    assert sum(r.get("si", 0) for r in si_idx["regions"]) >= 12000
    assert sum(r.get("cls", 0) for r in si_idx["regions"]) >= 12000
    assert sum(r.get("mj", 0) for r in si_idx["regions"]) >= 2300
    assert sum(r.get("tt", 0) for r in si_idx["regions"]) >= 1000
    page = (DIST / "schools" / "전라남도-목포시.html").read_text(encoding="utf-8")
    for k in ['id="algToggle"', 'id="algChips"', 'id="algAvoid"', "내 아이 알레르기 체크", 'id="dDday"', 'id="dClass"',
              'id="dTT"', 'id="dSI"', "data-tip", "ddInfo", "upcomingDD", "renderTT", "renderSI", "aa_allergy_v1",
              '"ttFrom"', '"siYear"']:
        assert k in page, k
    css = (DIST / "css" / "site.css").read_text(encoding="utf-8")
    for k in [".al::after", ".al.hit", ".dish.warn", ".dd.exam", ".dd.vac", ".si-card", ".tt-tbl", ".alg-chip"]:
        assert k in css, k
    idx = (DIST / "schools" / "index.html").read_text(encoding="utf-8")
    for k in ["내 아이 알레르기 체크", "D-day", "이번 주 시간표", "학교알리미"]:
        assert k in idx, k


def test_kids_library_care_data_contract():
    kj = json.loads((DIST / "data" / "kids" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert kj["count"] == len(kj["items"]) > 20
    k0 = kj["items"][0]
    assert {"i", "n", "est", "cl", "pp", "prm", "bu", "af", "tc", "ml"} <= set(k0)
    lj = json.loads((DIST / "data" / "library" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert lj["count"] == len(lj["items"]) > 5
    assert {"n", "tp", "wo", "wc", "se", "bk", "ln"} <= set(lj["items"][0])
    cj = json.loads((DIST / "data" / "care" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert cj["count"] == len(cj["items"]) and cj["s"] > 0
    assert any(x["k"] == "s" and x["ft"] for x in cj["items"])
    kinds = {x["k"] for x in cj["items"]}
    assert kinds <= {"s", "c", "t"}
    ki = json.loads((DIST / "data" / "kids_index.json").read_text(encoding="utf-8"))
    li = json.loads((DIST / "data" / "library_index.json").read_text(encoding="utf-8"))
    ci = json.loads((DIST / "data" / "care_index.json").read_text(encoding="utf-8"))
    assert ki["total"] == 8111 and li["total"] == 3627 and ci["total"] == 120850
    assert len(ki["regions"]) == 233 and len(li["regions"]) == 233 and len(ci["regions"]) == 233


def test_five_tab_favorites_contract():
    app = (DIST / "js" / "app.js").read_text(encoding="utf-8")
    css = (DIST / "css" / "site.css").read_text(encoding="utf-8")
    # 5탭 통합 찜 저장소: type+id 키(aa_fav_v2), 이전 학원 전용 키 이전, 구분 칩/배지
    for k in ["aa_fav_v2", "aa_fav_v1", "academy", "schools", "kids", "library", "care", "dolbom",
              "data-fav-filter", "ftype ft-", "syncFavButtons"]:
        assert k in app, k
    for k in [".fav-chips", ".ftype.ft-schools", ".ftype.ft-kids", ".ftype.ft-library", ".ftype.ft-care", ".ftype.ft-dolbom", ".ac-badges"]:
        assert k in css, k
    # 카드 오른쪽 상단 고정: ac-price flex-shrink:0
    assert re.search(r"\.ac-price\{[^}]*flex-shrink:0", css), "ac-price flex-shrink:0"
    assert "flex:0 0 auto" in css.split(".ac-price{")[1].split("}")[0]
    # 4개 탭 지역 페이지: 카드·상세 모달 ★ 찜 버튼과 타입별 저장 (돌봄·아동센터 = dolbom)
    for tab, typ in [("care", "dolbom"), ("schools", "schools"), ("kids", "kids"), ("library", "library"), ("care-sports", "care")]:
        page = (DIST / tab / "전라남도-목포시.html").read_text(encoding="utf-8")
        assert 'id="dFav"' in page and "☆ 찜하기" in page, tab
        assert f'var FAV_TYPE = "{typ}"' in page, tab
        assert "data-fav-type" in page and "AStore.toggleFav(favSnap(it))" in page, tab
        assert "AOpenDetailById=function" in page, tab
        assert "act-btn fav" in page and "AStore.syncFavButtons(listEl)" in page, tab
        assert "dlg-tools" in page, tab
    # 체육·돌봄 거리 배지 전용 클래스
    care = (DIST / "care-sports" / "전라남도-목포시.html").read_text(encoding="utf-8")
    assert "ac-price dist" in care
    # 학원 페이지: 카드 배지 래퍼·상세 찜 유지
    reg = (DIST / "region" / "전라남도-목포시.html").read_text(encoding="utf-8")
    assert 'el("div", "ac-badges")' in reg and 'id="dFav"' in reg


def test_search_hub_contract():
    hub = json.loads((DIST / "data" / "search_hub.json").read_text(encoding="utf-8"))
    assert hub["totals"] == {"a": 138459, "s": 12533, "k": 8111, "l": 3627, "c": 120850, "d": 9628}
    assert len(hub["regions"]) == 233
    kws = {k["k"]: k for k in hub["kw"]}
    for k in ("초등학교", "중학교", "고등학교", "급식", "학사일정", "유치원", "도서관", "공공도서관", "태권도", "체육시설",
              "돌봄", "지역아동센터", "초등돌봄교실", "공동육아나눔터", "아이돌봄서비스", "틈새돌봄", "청소년수련시설"):
        assert k in kws, k
        assert kws[k]["total"] == sum(c for _, c in kws[k]["by"])
    assert kws["돌봄"]["t"] == "dolbom" and kws["초등돌봄교실"]["t"] == "dolbom"
    mokpo_idx = next(i for i, r in enumerate(hub["regions"]) if r["slug"] == "전라남도-목포시")
    assert kws["태권도"]["by"] and dict(kws["태권도"]["by"]).get(mokpo_idx, 0) > 0
    assert dict(kws["초등돌봄교실"]["by"]).get(mokpo_idx, 0) == 32
    assert len(hub["names"]["schools"]) == 12533 and len(hub["names"]["kids"]) == 8111 and len(hub["names"]["library"]) == 3627
    assert len(hub["names"]["dolbom"]) == 3638
    # 이름 항목은 [이름, 지역idx, 상세id] — id로 지역 페이지 상세 모달(#id)에 바로 연결한다
    assert any(row[0] == "목포고등학교" and row[2] for row in hub["names"]["schools"])
    assert any("지역아동센터" in row[0] for row in hub["names"]["dolbom"])
    # 통합 검색 스크립트가 모든 페이지에 실린다
    assert "AHub" in (DIST / "js" / "search.js").read_text(encoding="utf-8")


def test_dolbom_tab_contract():
    """🧸 돌봄·아동센터 전용 탭 — 6개 유형 통합·유형 칩·상세 모달·찜 연동."""
    di = json.loads((DIST / "data" / "dolbom_index.json").read_text(encoding="utf-8"))
    assert di["total"] == 9628
    assert di["counts"] == {"c": 2488, "e": 5990, "g": 430, "p": 232, "h": 164, "t": 324}
    assert len(di["regions"]) == 233 and sum(r["n"] for r in di["regions"]) == 9628
    payload = json.loads((DIST / "data" / "dolbom" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert payload["count"] == len(payload["items"]) == 34
    kinds = {x["k"] for x in payload["items"]}
    assert kinds == {"e", "g", "p"}
    e = next(x for x in payload["items"] if x["k"] == "e")
    assert e["n"] and e["a"] and e["ec"][0] >= 1 and e["lat"] and e["lng"]
    g = next(x for x in payload["items"] if x["k"] == "g")
    assert "공동육아나눔터" in g["n"] and g["op"] and g["rf"]
    p = next(x for x in payload["items"] if x["k"] == "p")
    assert p["t"] and ("fx" in p)
    # 전국 유형 모두 233개 지역 JSON에 존재
    all_kinds = set()
    for pth in (DIST / "data" / "dolbom").glob("*.json"):
        all_kinds |= {x["k"] for x in json.loads(pth.read_text(encoding="utf-8"))["items"]}
    assert all_kinds == {"c", "e", "g", "p", "h", "t"}
    # 돌봄 메인·지역 페이지 마크업
    idx = (DIST / "care" / "index.html").read_text(encoding="utf-8")
    for k in ["돌봄·아동센터", "/data/dolbom_index.json", "지역아동센터", "초등돌봄교실", "공동육아나눔터", "아이돌봄서비스", "틈새돌봄", "/care-sports/"]:
        assert k in idx, k
    page = (DIST / "care" / "전라남도-목포시.html").read_text(encoding="utf-8")
    for k in ['id="detail"', 'id="dInfo"', 'var FAV_TYPE = "dolbom"', 'data-loc-base="/care/"', "/data/dolbom/",
              'class="fbtn', 'data-kind="e"', 'class="fbtn', "초등돌봄교실", "📍 내 위치 가까운 순", "운영시간", "/care-sports/전라남도-목포시.html"]:
        assert k in page, k
    # 기존 /care-sports/ URL 호환 유지
    cs = (DIST / "care-sports" / "index.html").read_text(encoding="utf-8")
    assert "체육" in cs and "/care/" in cs
    assert list((DIST / "care-sports").glob("*.html")) and len(list((DIST / "care-sports").glob("*.html"))) == 234


def test_safety_tab_contract():
    """🚸 안전·놀이터(/safety/) — 전국 어린이보호구역(스쿨존·CCTV) + 학교·유치원 안전 배지."""
    si = json.loads((DIST / "data" / "safety_index.json").read_text(encoding="utf-8"))
    assert si["zones"] == 14162 and si["playgrounds"] == 85547 and si["total"] == 14162 + 85547
    assert si["cctv"] == 11369 and si["cctv_n"] == 31171
    assert si["by_kind"]["elem"] == 6767 and si["by_kind"]["kids"] == 4175 and si["by_kind"]["day"] == 2932
    assert len(si["regions"]) == 233 and sum(r["z"] for r in si["regions"]) == 14162 and sum(r["p"] for r in si["regions"]) == 85547
    mokpo = next(r for r in si["regions"] if r["slug"] == "전라남도-목포시")
    assert mokpo["z"] == 96 and mokpo["p"] == 423 and mokpo["n"] == 519 and mokpo["cctv"] == 50 and mokpo["cn"] == 184
    payload = json.loads((DIST / "data" / "safety" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    assert payload["count"] == len(payload["items"]) == 96 + 423
    z0 = payload["items"][0]
    assert {"k", "i", "n", "kd", "a", "lat", "lng", "pol", "cy", "cn", "w", "ref"} <= set(z0)
    assert any(x["cy"] == "Y" and x["cn"] for x in payload["items"])
    # 2026-12-25: 행정안전부 어린이놀이시설(15124519) 전국 전수 연동 — 이름·주소·설치일·설치장소·운영상태
    p0 = next(x for x in payload["items"] if x["k"] == "p")
    assert {"k", "i", "n", "a", "lat", "lng", "place", "duty", "pub", "oper", "ino", "instl", "rgn", "sn"} <= set(p0)
    assert p0["place"] and p0["oper"] in ("운영", "이용금지") and len(p0["instl"]) == 10
    assert sum(1 for x in payload["items"] if x["k"] == "p") == 423
    # 학교·유치원 카드 연동 데이터(같은 시·군·구 스쿨존, 이름 또는 150m 이내 좌표)
    sc = json.loads((DIST / "data" / "schools" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    schools_sz = [x for x in sc["items"] if x.get("sz")]
    assert len(schools_sz) >= 25
    assert {"i", "n", "kd", "cy", "cn", "pol", "w", "lat", "lng", "a", "ref"} <= set(schools_sz[0]["sz"])
    assert any(x["sz"].get("cn") for x in schools_sz)
    kd = json.loads((DIST / "data" / "kids" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    kids_sz = [x for x in kd["items"] if x.get("sz")]
    assert len(kids_sz) >= 25
    # 안전·놀이터 탭 페이지 마크업
    idx = (DIST / "safety" / "index.html").read_text(encoding="utf-8")
    for k in ["안전·놀이터", "/data/safety_index.json", "어린이보호구역", "CCTV", "시·도별 스쿨존·CCTV·놀이시설 보유 현황", "어린이놀이시설", "85,547", "15124519", 'href="/safety/"']:
        assert k in idx, k
    assert "활용신청" not in idx and "어린이놀이시설(놀이터) 정보는 준비 중입니다." not in idx
    page = (DIST / "safety" / "전라남도-목포시.html").read_text(encoding="utf-8")
    for k in ['id="detail"', 'id="dInfo"', 'var FAV_TYPE = "safety"', 'data-loc-base="/safety/"', "/data/safety/",
              'class="fbtn', 'data-kind="초등학교"', '📍 내 위치 가까운 순', 'id="cctvOnly"', "CCTV 설치 구역만", "/schools/전라남도-목포시.html",
              'data-kind="놀이시설"', 'id="playFilters"', 'id="playOper"', 'class="fbtn pbtn', 'class="fbtn obtn', 'id="resultLabel"']:
        assert k in page, k
    # 학교·유치원 페이지 안전 배지·상세 모달 연동
    for tab in ("schools", "kids"):
        pg = (DIST / tab / "전라남도-목포시.html").read_text(encoding="utf-8")
        for k in ['id="dSafety"', 'id="dSafetyTitle"', "szBadge", "어린이보호구역", "/safety/", "/safety/전라남도-목포시.html"]:
            assert k in pg, (tab, k)
    # 상단 탭·모바일 하단 6탭 모두에 안전·놀이터 포함
    home = (DIST / "index.html").read_text(encoding="utf-8")
    assert 'href="/safety/"' in home and "안전·놀이터" in home
    mnav = home[home.find('class="mnav"'):]
    mnav = mnav[:mnav.find("</nav>")]
    assert mnav.count("<a ") == 6 and 'href="/safety/"' in mnav
    for t in ("schools", "kids", "care", "library", "care-sports"):
        tp = (DIST / t / "index.html").read_text(encoding="utf-8")
        assert 'class="ptabs"' in tp and 'href="/safety/"' in tp and "안전·놀이터" in tp, t


def test_instant_list_on_location_hubs_and_home():
    """내 위치 즉시 목록(AInstant) — 탭 허브·홈에서 한 번 더 누르지 않고 시·군·구 목록을 바로 렌더."""
    js = (DIST / "js" / "instant.js").read_text(encoding="utf-8")
    for k in ["AInstant", "instantList", "region-head", "location.pathname+\"#\"", "DOMParser", "idMap"]:
        assert k in js, k
    # 6개 탭 허브: 즉시 목록 컨테이너 + AInstant 바인딩 + 인덱스 경로, 히어로의 중복 탭 이동 버튼 제거
    for tab, idx_path, near_name in [
        ("schools", "/data/schools_index.json", "학교·급식·학사"),
        ("kids", "/data/kids_index.json", "유치원"),
        ("library", "/data/library_index.json", "도서관·열람실"),
        ("care", "/data/dolbom_index.json", "돌봄·아동센터"),
        ("safety", "/data/safety_index.json", "안전·놀이터"),
        ("care-sports", "/data/care_index.json", "체육·돌봄"),
    ]:
        idx = (DIST / tab / "index.html").read_text(encoding="utf-8")
        assert 'id="instantList"' in idx and "AInstant.bind" in idx and idx_path in idx and near_name in idx, tab
        assert "/js/instant.js?v=" in idx, tab
        assert "탭</a>" not in idx, tab
    # 홈(학원): 즉시 목록 + id 충돌(q→aiq) 회피
    home = (DIST / "index.html").read_text(encoding="utf-8")
    assert 'id="instantList"' in home and "AInstant.bind" in home and "idMap" in home and "aiq" in home
    assert "/js/instant.js?v=" in home
    # CSS: 즉시 목록 배너·숨김
    css = (DIST / "css" / "site.css").read_text(encoding="utf-8")
    for k in [".instant-wrap", ".instant-banner", ".instant-loading"]:
        assert k in css, k
    # 유치원·도서관: 내 위치 가까운 순 정렬 옵션(dist) 추가
    for tab in ("kids", "library"):
        page = (DIST / tab / "전라남도-목포시.html").read_text(encoding="utf-8")
        assert 'value="dist"' in page, tab


def test_custom_select_bottom_sheet_picker_contract():
    """모든 기본 <select> → 커스텀 흰색 바텀시트/모달 피커(APicker) 교체 계약.

    - 사이트 모든 HTML 페이지가 /js/picker.js 를 싣고, 페이지 안의 <select> 는 #sort 하나뿐이다(전수).
    - 피커는 네이티브 select 를 시각적으로 숨기고(apick-native) 값·change 이벤트 호환을 유지하며
      깔끔한 버튼(.apick-btn) + 흰색 바텀시트(모바일 하단 밀착)/모달(데스크톱)을 연다.
    - 늦게 주입되는 select(AInstant 즉시 목록)도 MutationObserver 로 자동 교체한다.
    """
    js = (DIST / "js" / "picker.js").read_text(encoding="utf-8")
    for k in ["APicker", "apick-native", "apick-btn", "apickSheet", "MutationObserver", "aria-haspopup",
              "aria-modal", "data-apick-idx", "정렬 방식 고르기", "change", "Object.defineProperty"]:
        assert k in js, k
    # 전 HTML 페이지: 피커 스크립트 로드 + 남은 <select 는 #sort 하나뿐(전부 피커가 교체)
    pages = list(DIST.rglob("*.html"))
    assert len(pages) >= 1630
    no_js, extra_sel = [], []
    for p in pages:
        t = p.read_text(encoding="utf-8")
        if "/js/picker.js?v=" not in t:
            no_js.append(str(p.relative_to(DIST)))
        for m in re.finditer(r"<select\b[^>]*>", t):
            if not m.group(0).startswith('<select id="sort" aria-label="정렬">'):
                extra_sel.append((str(p.relative_to(DIST)), m.group(0)[:80]))
    assert not no_js, no_js[:10]
    assert not extra_sel, extra_sel[:10]
    # 탭별 지역 페이지: 모두 #sort 가 있고(피커가 교체), 다른 select 없음
    for tab in ["region", "schools", "kids", "library", "care", "care-sports", "safety"]:
        page = (DIST / tab / "전라남도-목포시.html").read_text(encoding="utf-8")
        assert page.count("<select") == 1 and '<select id="sort"' in page, tab
        assert "/js/picker.js?v=" in page, tab
    # 탭 허브(index)는 select 자체가 없다(AInstant 즉시 목록이 들어오면 피커가 자동 교체)
    for tab in ["", "schools", "kids", "library", "care", "care-sports", "safety"]:
        idx = (DIST / tab / "index.html").read_text(encoding="utf-8")
        assert "<select" not in idx and "/js/picker.js?v=" in idx, tab
    # CSS: 네이티브 select 숨김 · 버튼 · 흰색 시트/모달 · 모바일 하단 밀착 · 선택 체크
    css = (DIST / "css" / "site.css").read_text(encoding="utf-8")
    for k in ["select.apick-native", "clip-path:inset(50%)", ".apick-btn", ".apick-modal .apick-panel",
              ".apick-item.on", ".apick-check", "@keyframes apick-up", "align-items:flex-end"]:
        assert k in css, k
    assert re.search(r"@media\(max-width:640px\)\{[^@]*\.apick-modal\{[^}]*align-items:flex-end", css), "모바일 하단 밀착"
    assert re.search(r"@media\(max-width:640px\)\{[^@]*\.apick-modal \.apick-panel\{[^}]*border-radius:20px 20px 0 0", css), "모바일 바텀시트 라운드"



def test_school_schedule_vacation_merged():
    """방학 배지 중복 제거 — 같은 겨울방학이 이름·주별로 여러 행이어도 한 사건으로 묶여 배지가 1개만 뜬다."""
    payload = json.loads((DIST / "data" / "schools" / "전라남도-목포시.json").read_text(encoding="utf-8"))
    by_name = {x["n"]: x for x in payload["items"]}
    # 목포덕인고: '겨울방학 선언'(12.31) + 주별 '겨울방학'(1.4·1.11·1.18·1.25~) → 12.31~1.29 '겨울방학' 1건
    deokin = by_name["목포덕인고등학교"]["s"]
    vac = [e for e in deokin if "방학" in e[2]]
    assert len(vac) == 1 and vac[0][0] == "20261231" and vac[0][1] == "20270129" and vac[0][2] == "겨울방학", vac
    # 목포백련초: '겨울방학식'(1.8) + 주별 '겨울방학'(1.11~) → 1.8~1.29 '겨울방학식' 1건, 졸업식·종업식은 같은 날 각각 유지
    baek = by_name["목포백련초등학교"]["s"]
    vac2 = [e for e in baek if "방학" in e[2]]
    assert len(vac2) == 1 and vac2[0][0] == "20270108" and vac2[0][2] == "겨울방학식", vac2
    assert any(e[0] == "20270108" and e[2] == "졸업식" for e in baek)
    assert any(e[0] == "20270108" and e[2] == "종업식" for e in baek)
    # 전국 학교: 방학 핵심 라벨이 같은 이름으로 2건 이상 남아 배지가 두 번 뜨는 사례가 없어야 한다
    # (같은 날 겹치는 졸업식·종업식은 페이지 JS 가 '졸업·종업식' 하나로 묶는다)
    # 페이지 JS 계약: 계절별 이모지(겨울 ❄️·여름 🏖️·봄 🌸·졸업 🎓·일반 📅) + 카테고리 1개 배지 + D-day 표기
    page = (DIST / "schools" / "전라남도-목포시.html").read_text(encoding="utf-8")
    for k in ["❄️", "🏖️", "🌸", "🎓", "📅", "겨울.*방학", "여름.*방학", "학년말.*방학", "졸업·종업식", "ddOpenEnd", "ddDateText", '"schedTo"']:
        assert k in page, k
    css = (DIST / "css" / "site.css").read_text(encoding="utf-8")
    for k in [".dd.winter", ".dd.spring", ".dd.grad", ".dd.event"]:
        assert k in css, k


def test_tab_region_count_text_matches_actual_regions():
    """탭 페이지 '총 N개 지역' 표기가 실제 지역 수(233, 연기군→세종·군위군→대구 통합)와 같아야 한다."""
    idx = json.loads((DIST / "data" / "search_index.json").read_text(encoding="utf-8"))
    n = len(idx["regions"])
    assert n == 233
    for tab in ("schools", "care", "safety", "library", "kids", "care-sports"):
        h = (DIST / tab / "index.html").read_text(encoding="utf-8")
        assert "총 235개 지역" not in h, tab
        assert f"총 {n}개 지역" in h, tab
