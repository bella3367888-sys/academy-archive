#!/usr/bin/env python3
"""우리동네좋은학원 정적 사이트 빌더.

입력
  data/academies.json (없으면 data/academies.json.gz)  — 학원 1곳 = 1레코드
  data/region_coords.json                             — 235개 시·군·구 중심 좌표
  scripts/search.js, scripts/app.js                   — 공용 검색·위치·찜·비교 모듈
  assets/icons, assets/og, assets/brand              — PWA 아이콘·OG 카드·전남포스트 로고

출력 (dist/)
  index.html                         메인: 큰 검색창(현재 위치 우선) · 과목/지역 찾기 · 전남·광주 우선
  region/{sido}-{sigungu}.html        시·군·구 페이지 (235곳): 분야별 시세 차트·동네/스마트 칩·비교함·찜·상세 모달
  data/{slug}.json                   지역별 경량 JSON (lazy fetch)
  data/search_index.json             지역·동네·과목 검색 인덱스 (전국 13만 곳 일괄 로드 방지)
  data/regions_geo.json              235개 시·군·구 중심 좌표
  css/site.css, js/search.js, js/app.js
  manifest.webmanifest, 아이콘·OG·파비콘, about.html, privacy.html, 404.html, sitemap.xml, robots.txt

Cloudflare Pages 파일 한도(20,000개) 안에 넉넉히 들어온다(약 500개).
ADSENSE_CLIENT 가 비어 있으면 광고 영역 자체를 넣지 않는다(더미 광고 박스 없음).
"""
from __future__ import annotations

import gzip
import hashlib
import html
import json
import os
import re
import shutil
import statistics
import urllib.parse
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import sys as _sys_x
_sys_x.path.insert(0, str(Path(__file__).resolve().parent))
import xlink as XL  # 2026-12-22 전 사이트 공통 교차 링크
import loccta as LC  # 2026-12-22 홈 맨 위 '📍 내 위치부터 눌러 주세요' 강조 바

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = os.environ.get("SITE_URL", "https://academy.jeonnampost.kr").strip().rstrip("/")
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT", "").strip()
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "champ8@naver.com").strip()
BRAND_NAME = "우리동네좋은학원"
JP_HOME = "https://jeonnampost.kr/"
ICON_VERSION = "20261221icon"
DATA_JSON = ROOT / "data" / "academies.json"
DATA_GZ = ROOT / "data" / "academies.json.gz"
COORDS_JSON = ROOT / "data" / "region_coords.json"
DIST_DIR = ROOT / "dist"
REGION_DIR = DIST_DIR / "region"
DATA_DIR = DIST_DIR / "data"
CSS_DIR = DIST_DIR / "css"
JS_DIR = DIST_DIR / "js"
ASSETS = ROOT / "assets"

PWA_ICON_FILES = ("icon-192.png", "icon-512.png", "icon-maskable-192.png", "icon-maskable-512.png",
                  "apple-touch-icon.png", "favicon.ico", "favicon-16x16.png", "favicon-32x32.png")
OG_FILES = ("og-card.png", "og-card.webp")
OG_IMAGE_NAME = "og-card.png"
OG_IMAGE_ALT = "우리동네좋은학원 — 전국 학원·교습소 교습비 한눈에"

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]
PRIORITY_SIDOS = ("전라남도", "광주광역시")
SIDO_SHORT = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "광주광역시": "광주",
    "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원",
    "충청북도": "충북", "충청남도": "충남", "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북",
    "경상남도": "경남", "제주특별자치도": "제주",
}
FEATURED_REGIONS = [
    ("전라남도", "목포시"), ("전라남도", "무안군"), ("전라남도", "여수시"), ("전라남도", "순천시"),
    ("광주광역시", "북구"), ("광주광역시", "광산구"), ("서울특별시", "강남구"), ("서울특별시", "서초구"),
    ("경기도", "수원시"), ("부산광역시", "해운대구"), ("대구광역시", "수성구"), ("제주특별자치도", "제주시"),
]
CHART_CATS = ["입시·보습", "영어·수학", "예체능", "외국어·국제화", "코딩·컴퓨터", "직업·자격"]
CAT_CLASS = {
    "예체능": "cat-art", "입시·보습": "cat-study", "외국어·국제화": "cat-lang", "영어·수학": "cat-math",
    "직업·자격": "cat-job", "코딩·컴퓨터": "cat-it", "기타": "cat-etc",
}
CAT_SHORT = {
    "입시·보습": "입시·보습", "영어·수학": "영어·수학", "예체능": "예체능", "외국어·국제화": "외국어·국제화",
    "코딩·컴퓨터": "코딩·컴퓨터", "직업·자격": "직업·자격", "기타": "기타",
}
KEYWORDS = [
    "수학", "영어", "국어", "과학", "사회", "한국사", "논술", "독서", "피아노", "음악", "미술", "무용", "발레",
    "바이올린", "드럼", "성악", "댄스", "한자", "외국어", "중국어", "일본어", "코딩", "컴퓨터", "로봇", "독서실",
    "보습", "입시", "유아", "초등", "중등", "고등", "성인", "바리스타", "미용", "제과", "요리", "주산", "웅변",
    "스피치", "만화", "수영", "바둑", "사진", "예체능", "직업",
]
SUBJECT_SHOWCASE = ["수학", "영어", "국어", "피아노", "미술", "음악", "무용", "코딩"]
POPULAR_Q = ["목포 수학", "강남구 영어", "옥암동", "피아노", "독서실", "코딩"]

CSS_VERSION = ""
JS_VERSION = ""

# 모든 페이지 <head> 끝에 넣는 스크롤 최상단 복원 스크립트 (2026-12-30) — 뒤로/앞으로 가기·bfcache 복원 때도 맨 위에서 시작.
SCROLL_TOP_RESTORE = ("<script>(function(){try{if('scrollRestoration' in history)history.scrollRestoration='manual';}catch(e){}"
                      "function _wt(){try{if(!location.hash)window.scrollTo(0,0);}catch(e){}}"
                      "window.addEventListener('pageshow',_wt);window.addEventListener('popstate',_wt);})();</script>")

# 2026-12-30 리디자인 A조(우리동네+ 시안 A+) — site.css 뒤 override → patch 순서로 링크 1줄씩.
# 빌드가 dist/css/ 로 함께 복사하므로 자동 재빌드 뒤에도 리디자인이 유지된다.
REDESIGN_CSS = ("academy_override.css", "academy_patch.css")
REDESIGN_LINKS = "".join(f'<link rel="stylesheet" href="/css/{n}?v=20270101">' for n in REDESIGN_CSS)
# 2026-12-31 제미나이 보완 CSS — 공통 hub_ecosystem_polish.css + academy_polish.css (REDESIGN_LINKS 뒤)
POLISH_CSS = ("hub_ecosystem_polish.css", "academy_polish.css")
POLISH_LINKS = "".join(f'<link rel="stylesheet" href="/css/{n}?v=20270101">' for n in POLISH_CSS)

# 통합 플랫폼 탭 구성 — key, 경로, 아이콘, 탭 이름, 하단바 짧은 이름(빈 값이면 모바일 하단 5탭에서 제외)
# 순서는 상단 6개 캠퍼스 메뉴(PTABS_MENU)와 동일하게 둔다 — 상·하단 6탭 순서 일치(2026-12-30: 학원·교습비가 1번 탭).
TABS = [
    ("academy", "/", "✏️", "학원·교습비", "학원"),
    ("schools", "/schools/", "🏫", "학교·급식·학사", "학교"),
    ("dolbom", "/care/", "🧸", "돌봄·아동센터", "돌봄"),
    ("safety", "/safety/", "🚸", "안전·놀이터", "안전"),
    ("library", "/library/", "📚", "도서관·열람실", "도서관"),
    ("kids", "/kids/", "🐥", "유치원", "유치원"),
]
TAB_BY_KEY = {t[0]: t for t in TABS}

# 첫 화면 6개 캠퍼스 메뉴 — 학원·교습비가 1번 탭(홈 /), 그다음 학교·급식 → 돌봄 → 안전 → 도서관 → 유치원
PTABS_MENU = [
    ("academy", "/", "✏️", "학원·교습비"),
    ("schools", "/schools/", "🏫", "학교·급식"),
    ("dolbom", "/care/", "🧸", "돌봄"),
    ("safety", "/safety/", "🚸", "안전"),
    ("library", "/library/", "📚", "도서관"),
    ("kids", "/kids/", "🐥", "유치원"),
]


def ptabs_html(active: str = "academy") -> str:
    out = []
    for key, href, icon, label in PTABS_MENU:
        on = ' class="ptab on" aria-current="page"' if key == active else ' class="ptab"'
        out.append(f'<a{on} href="{href}" title="{E(TAB_BY_KEY[key][3])}">'
                   f'<span class="pti" aria-hidden="true">{icon}</span><span class="ptt">{E(label)}</span></a>')
    return '<nav class="ptabs" aria-label="우리동네좋은학원 6개 메뉴">' + "".join(out) + '</nav>'

def E(s) -> str:
    return html.escape(str(s), quote=True)


def ad_slot(label: str) -> str:
    if not ADSENSE_CLIENT:
        return ""
    return f'<div class="ad-slot">{html.escape(label)}</div>'


def adsense_head_tag() -> str:
    if not ADSENSE_CLIENT:
        return ""
    return ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={html.escape(ADSENSE_CLIENT)}" crossorigin="anonymous"></script>')


def slugify(text: str) -> str:
    return re.sub(r"[^0-9a-zA-Z가-힣]+", "-", text).strip("-")


def region_slug(sido: str, sigungu: str) -> str:
    return slugify(f"{sido}-{sigungu}")


def fmt_won(v: int) -> str:
    return f"{int(v):,}원"


def load_data() -> list[dict]:
    if DATA_JSON.exists():
        return json.loads(DATA_JSON.read_text(encoding="utf-8"))
    if DATA_GZ.exists():
        with gzip.open(DATA_GZ, "rt", encoding="utf-8") as f:
            return json.load(f)
    raise SystemExit("data/academies.json(.gz) 이 없습니다. scripts/build_dataset.py 를 먼저 실행하세요.")


def load_coords() -> dict:
    if not COORDS_JSON.exists():
        raise SystemExit("data/region_coords.json 이 없습니다.")
    return json.loads(COORDS_JSON.read_text(encoding="utf-8"))["regions"]


def hay_of(a: dict) -> str:
    parts = [a.get("name", ""), a.get("course", ""), a.get("dong", ""), a.get("addr", ""), a.get("cat", ""), a.get("realm", "")]
    parts += [str(p[0]) for p in (a.get("t") or []) if p]
    return " ".join(parts).lower()


def flags_of(a: dict) -> list[str]:
    hay = hay_of(a)
    fl = []
    if any(w in hay for w in ("유아", "유치", "어린이", "키즈", "영아", "유치부")):
        fl.append("infant")
    if any(w in hay for w in ("유아", "초등", "어린이", "키즈", "유치")):
        fl.append("elem")
    if any(w in hay for w in ("중등", "중학", "고등", "입시", "내신", "수능")):
        fl.append("midhigh")
    if a.get("cat") in ("영어·수학", "외국어·국제화") or any(w in hay for w in ("영어", "수학", "영수")):
        fl.append("engmath")
    if a.get("cat") == "예체능":
        fl.append("art")
    if a.get("cat") == "외국어·국제화" or any(w in hay for w in ("중국어", "일본어", "외국어", "국제화", "어학")):
        fl.append("lang")
    if a.get("cat") == "코딩·컴퓨터" or any(w in hay for w in ("코딩", "컴퓨터", "프로그래밍", "로봇", "소프트웨어")):
        fl.append("it")
    tnames = [str(p[0]) for p in (a.get("t") or []) if p]
    if (a.get("realm") == "독서실" or "독서실" in a.get("name", "") or "독서실" in a.get("course", "")
            or "스터디카페" in hay or any(("독서실" in n or "1일" in n or "1시간" in n or "시간권" in n) for n in tnames)):
        fl.append("rd")
    return fl


def item_median(a: dict) -> int:
    fees = sorted(float(p[1]) for p in (a.get("t") or []) if p and p[1])
    if not fees:
        return 0
    m = len(fees) // 2
    v = fees[m] if len(fees) % 2 else (fees[m - 1] + fees[m]) / 2
    return int(round(v))


def chart_for(arr: list[dict]) -> list[dict]:
    out = []
    for c in CHART_CATS:
        sub = [a for a in arr if a["cat"] == c]
        if not sub:
            continue
        vals = [a["tmin"] for a in sub if a.get("tmin") and "rd" not in a["_flags"]]
        if not vals:
            vals = [a["tmin"] for a in sub if a.get("tmin")]
        out.append({"cat": c, "n": len(sub), "nf": len(vals), "med": int(statistics.median(vals)) if vals else 0})
    return out


# ---------------------------------------------------------------------------
# 모눈 공책 교습비 비교 피드 — 과목별·연령대별·동별 교습비 통계
# ---------------------------------------------------------------------------
SUBJECTS = [
    ("math", "수학", ("수학",)),
    ("eng", "영어", ("영어",)),
    ("kor", "국어", ("국어", "논술")),
    ("sci", "과학", ("과학",)),
    ("art", "예체능", ("피아노", "음악", "미술", "무용", "발레", "바이올린", "드럼", "성악", "댄스", "태권도",
                       "합기도", "검도", "유도", "수영", "바둑", "만화", "웅변", "스피치", "체육")),
    ("code", "코딩", ("코딩", "컴퓨터", "프로그래밍", "로봇", "소프트웨어")),
    ("lang", "외국어", ("중국어", "일본어", "외국어", "국제화", "영어회화", "회화")),
]
SUBJ_KEY = {k: k for k, _l, _w in SUBJECTS}
SUBJ_QRY = {"math": "?q=수학", "eng": "?q=영어", "kor": "?q=국어", "sci": "?q=과학",
            "art": "?cat=예체능", "code": "?q=코딩", "lang": "?cat=외국어·국제화"}
AGES = [("all", "전체", "전체"), ("infant", "영유아·유치원", "유"), ("elem", "초등", "초"),
        ("midhigh", "중·고등", "중·고"), ("arts", "예체능·어학", "예·어")]
AGE_KEYS = [a[0] for a in AGES]
_FEE_MIN, _FEE_MAX = 15000, 1200000
INFANT_KW = ("유아", "유치", "어린이", "키즈", "영아", "유치부")
ELEM_KW = ("초등", "초1", "초2", "초3", "초4", "초5", "초6", "초교")
MIDHIGH_KW = ("중등", "중학", "고등", "고1", "고2", "고3", "입시", "내신", "수능")
ARTS_KW = ("예체능", "어학", "회화", "피아노", "미술", "음악", "무용", "발레", "태권도", "중국어", "일본어")
_SUBJECT_CACHE: dict[str, tuple[str, ...]] = {}


def _match_subjects(text: str) -> tuple[str, ...]:
    hit = _SUBJECT_CACHE.get(text)
    if hit is None:
        hit = tuple(k for k, _l, kws in SUBJECTS if any(w in text for w in kws))
        _SUBJECT_CACHE[text] = hit
    return hit


def _age_groups_of(a: dict, hay: str) -> tuple[str, ...]:
    g = ["all"]
    if any(w in hay for w in INFANT_KW):
        g.append("infant")
    if any(w in hay for w in ELEM_KW):
        g.append("elem")
    if any(w in hay for w in MIDHIGH_KW):
        g.append("midhigh")
    if a.get("cat") in ("예체능", "외국어·국제화") or any(w in hay for w in ARTS_KW):
        g.append("arts")
    return tuple(g)


def _fee_rows(a: dict) -> list[tuple[str, int]]:
    """교습비 통계에 넣을 (과목키, 월 교습비) 목록 — 독서실·시간권·직업과정 총액 제외."""
    fl = a.get("_flags") or flags_of(a)
    if "rd" in fl:
        return []
    nm_sub = _match_subjects((a.get("name") or "") + " " + (a.get("course") or ""))
    out = []
    for p in (a.get("t") or []):
        if not p or not p[0] or not p[1]:
            continue
        try:
            fee = int(float(p[1]))
        except (TypeError, ValueError):
            continue
        if fee < _FEE_MIN or fee > _FEE_MAX:
            continue
        nm = str(p[0])
        cs = _match_subjects(nm)
        for k in (cs or nm_sub):
            out.append((k, fee))
    return out


def _stat_triple(fees: list[int]) -> list[int] | None:
    if len(fees) < 3:
        return None
    return [len(fees), int(statistics.median(fees)), int(round(statistics.mean(fees)))]


def region_subject_stats(arr: list[dict]) -> dict:
    """지역 하나의 과목별 교습비 통계 {과목키: [n, 중위, 평균]} (전체 연령)."""
    buckets: dict[str, list[int]] = defaultdict(list)
    for a in arr:
        for k, fee in _fee_rows(a):
            buckets[k].append(fee)
    out = {}
    for k, _l, _w in SUBJECTS:
        tri = _stat_triple(buckets.get(k, []))
        if tri:
            out[k] = tri
    return out


def build_tuition_feed(items: list[dict], region_stats: dict, ordered_regions: list, today: str) -> dict:
    """홈 '학군 교습비 비교 피드' + 지역 페이지 과목 차트용 데이터.

    - 전국(연령대별) 과목별 교습비 중위·평균
    - 전남·광주 27개 + 전국 대표 6개 지역: 연령대 × 동네(상위 8개) × 과목별 [n, 중위, 평균]
    """
    feed_keys: list[tuple[str, str]] = [
        ("전라남도", "목포시"), ("전라남도", "무안군"), ("전라남도", "여수시"), ("전라남도", "순천시"),
        ("광주광역시", "북구"), ("광주광역시", "광산구"),
    ]
    pri = sorted([k for k in region_stats if k[0] in PRIORITY_SIDOS], key=lambda k: (-region_stats[k]["count"], k))
    for k in pri:
        if k not in feed_keys:
            feed_keys.append(k)
    for k in FEATURED_REGIONS:
        if k in region_stats and k not in feed_keys:
            feed_keys.append(k)
    feed_slugs = {region_stats[k]["slug"]: k for k in feed_keys}

    natl: dict[str, dict[str, list[int]]] = {ag: {k: [] for k, _l, _w in SUBJECTS} for ag in AGE_KEYS}
    regions_buckets: dict[str, dict[str, dict[str, list[int]]]] = {}
    dong_counts: dict[str, Counter] = {}
    for k in feed_keys:
        slug = region_stats[k]["slug"]
        regions_buckets[slug] = {ag: defaultdict(lambda: defaultdict(list)) for ag in AGE_KEYS}
        dong_counts[slug] = Counter()

    for a in items:
        slug = region_stats[(a["sido"], a["sigungu"])]["slug"] if (a["sido"], a["sigungu"]) in region_stats else None
        in_feed = slug in feed_slugs
        hay = hay_of(a)
        ages = _age_groups_of(a, hay)
        if in_feed:
            dong = (a.get("dong") or "").strip()
            if dong:
                dong_counts[slug][dong] += 1
        for k, fee in _fee_rows(a):
            for ag in ages:
                natl[ag][k].append(fee)
            if in_feed:
                dong = (a.get("dong") or "").strip()
                for ag in ages:
                    rb = regions_buckets[slug][ag]
                    rb["전체"][k].append(fee)
                    if dong:
                        rb[dong][k].append(fee)

    national = {}
    for ag in AGE_KEYS:
        national[ag] = {}
        for k, _l, _w in SUBJECTS:
            tri = _stat_triple(natl[ag][k])
            if tri:
                national[ag][k] = tri

    regions_out = []
    for k in feed_keys:
        st = region_stats[k]
        slug = st["slug"]
        top_dongs = [d for d, _n in dong_counts[slug].most_common(8)]
        stats_out = {}
        for ag in AGE_KEYS:
            rb = regions_buckets[slug][ag]
            dmap = {}
            for dname in ["전체"] + top_dongs:
                subj_out = {}
                for kk, _l, _w in SUBJECTS:
                    tri = _stat_triple(rb.get(dname, {}).get(kk, []))
                    if tri:
                        subj_out[kk] = tri
                dmap[dname] = subj_out
            stats_out[ag] = dmap
        regions_out.append({
            "slug": slug, "label": k[1], "sido": k[0], "sigungu": k[1],
            "n": st["count"], "wt": st["with_tuition"], "med": st["median_tmin"],
            "dongs": [[d, dong_counts[slug][d]] for d in top_dongs],
            "stats": stats_out,
        })
    feed = {
        "updated": today,
        "subjects": [[k, l] for k, l, _w in SUBJECTS],
        "ages": [[k, l, s] for k, l, s in AGES],
        "national": national,
        "regions": regions_out,
    }
    return feed


def _feed_bar_html(key: str, label: str, tri: list, nat: list, href: str, where: str = "") -> str:
    n, med, avg = tri
    nnat, nmed, navg = nat if nat else (0, med, med)
    base = navg or nmed or 1
    mx = max(med, base) * 1.18
    pct = max(6.0, min(100.0, med / mx * 100)) if mx else 0.0
    bpct = min(98.0, base / mx * 100) if mx else 0.0
    delta = (med - base) / base * 100 if base else 0
    above = delta > 1.0
    cls = "above" if above else ""
    dcls = "up" if above else ("down" if delta < -1.0 else "")
    dtxt = (f"전국 평균 {fmt_won(int(round(base)))} 대비 {delta:+.0f}%".replace("+-", "-"))
    return (f'<a class="sb-row" href="{E(href)}" data-subj="{E(key)}">'
            f'<span class="idx-tab idx-{E(key)}">{E(label)}</span>'
            f'<span class="sb-track" aria-hidden="true"><i class="{cls}" style="width:{pct:.1f}%"></i>'
            f'<em style="left:{bpct:.1f}%"></em></span>'
            f'<span class="sb-val num">{fmt_won(med)}<small class="{dcls}">{where}{E(dtxt)}</small><small class="sb-n">{n:,}개 과정</small></span></a>')


def feed_rows_html(feed: dict, region_idx: int = 0, age: str = "all", dong: str = "전체") -> str:
    """피드 초기 SSR(서버 렌더) — 나머지는 FEED_JS 가 탭 클릭 시 다시 그린다."""
    reg = feed["regions"][region_idx] if feed.get("regions") else None
    if not reg:
        return ""
    subj_map = reg["stats"].get(age, {}).get(dong, {})
    nat = feed["national"].get(age, {})
    if not subj_map:
        return '<p class="sb-empty">이 연령대·동네에 공개된 교습비 과정이 아직 없습니다. 다른 연령대나 동네 탭을 눌러 보세요.</p>'
    out = []
    for k, label in feed["subjects"]:
        tri = subj_map.get(k)
        if not tri:
            continue
        out.append(_feed_bar_html(k, label, tri, nat.get(k), f'/region/{reg["slug"]}.html{SUBJ_QRY.get(k, "")}'))
    return "".join(out) if out else '<p class="sb-empty">이 연령대·동네에 공개된 교습비 과정이 아직 없습니다.</p>'


def age_tabs_html(extra_class: str = "") -> str:
    """대상 연령 탭 (영유아·유치원 | 초등 | 중·고등 | 예체능·어학) — 기본은 전체(아무것도 안 눌림)."""
    out = []
    for key, label, short in AGES[1:]:
        out.append(f'<button type="button" class="age-tab" data-age="{key}" aria-pressed="false">'
                   f'<span class="ag-dot" aria-hidden="true"></span>'
                   f'<span class="ag-long">{E(label)}</span><span class="ag-short">{E(short)}</span></button>')
    cls = "age-tabs" + ((" " + extra_class) if extra_class else "")
    return f'<div class="{cls}" role="group" aria-label="아이 연령대 선택">' + "".join(out) + '</div>'




def haversine(lat1, lng1, lat2, lng2):
    import math
    R = 6371.0
    r = math.radians
    dp = r(lat2 - lat1)
    dl = r(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(a)))


# ---------------------------------------------------------------------------
# 공용 스타일
# ---------------------------------------------------------------------------
SITE_CSS = r"""
:root{--bg:#F8FAFC;--card:#FFFFFF;--ink:#16233B;--muted:#5A6980;--soft:#8A97AB;
--navy:#1E3A5F;--navy-d:#152C4A;--navy-dd:#0F2138;--amber:#D97706;--amber-d:#B45309;--amber-l:#F5B04C;--amber-soft:#FEF6E7;--amber-line:#F5D9A8;
--forest:#1E3A5F;--forest-d:#152C4A;--forest-soft:#EDF3FA;--forest-line:#C3D5E9;--forest-bg:#D6E4F4;--forest-sh:rgba(30,58,95,.7);
--gold:#D97706;--gold-d:#B45309;--gold-soft:#FEF6E7;--gold-line:#F5D9A8;
--border:#E2E8F1;--chip:#EEF2F7;--good:#047857;--good-bg:#ECFDF5;--good-line:#A7F3D0;--bad:#E11D48;--bad-bg:#FFF1F2;--bad-line:#FECDD3;
--shadow:0 1px 2px rgba(22,35,58,.04),0 16px 36px -26px rgba(22,35,58,.30)}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth;scroll-padding-top:150px}
body{font-family:"Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;background-color:var(--bg);background-image:linear-gradient(180deg,#F0F5FB 0%,rgba(248,250,252,0) 380px);background-repeat:no-repeat;color:var(--ink);margin:0;line-height:1.65;font-size:15px;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
body.modal-open{overflow:hidden}
body.has-tray{padding-bottom:88px}
a{color:inherit}
.num,.price,td,th,time{font-variant-numeric:tabular-nums}
.wrap{--pad:16px;max-width:1080px;margin:0 auto;padding:0 var(--pad) 64px}
.skip{position:fixed;left:12px;top:-70px;z-index:500;background:var(--forest);color:#fff;padding:10px 16px;border-radius:10px;font-weight:800;font-size:13px;text-decoration:none;transition:top .15s}
.skip:focus{top:12px}
:focus-visible,a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid rgba(30,58,95,.45);outline-offset:2px}
/* 헤더 + 큰 검색창 */
header.top{position:sticky;top:0;z-index:120;margin:0 0 18px;border-bottom:1px solid rgba(226,232,241,.85);background:rgba(255,255,255,.86);-webkit-backdrop-filter:saturate(180%) blur(16px);backdrop-filter:saturate(180%) blur(16px);box-shadow:0 8px 26px -24px rgba(22,35,58,.5)}
.top-in{display:flex;justify-content:space-between;align-items:center;gap:12px;max-width:1080px;margin:0 auto;padding:10px 16px 4px;flex-wrap:wrap}
.brand{display:inline-flex;align-items:center;gap:9px;font-size:17px;font-weight:900;letter-spacing:-.01em;color:var(--ink);text-decoration:none;white-space:nowrap;line-height:1.2}
.brand .logo{width:28px;height:28px;flex:0 0 auto;border-radius:9px;display:block;box-shadow:0 6px 14px -7px rgba(30,58,95,.85)}
.brand em{font-style:normal;color:var(--forest)}
.top-right{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.top-link{font-size:12.5px;font-weight:700;color:var(--muted);text-decoration:none;white-space:nowrap}
.top-link:hover{color:var(--forest)}
.top-pills{display:flex;align-items:center;gap:5px}
.top-pill{display:inline-flex;align-items:center;gap:3px;border:1px solid var(--border);background:#fff;color:#3F4A43;border-radius:999px;padding:5px 10px;font-size:12px;font-weight:800;font-family:inherit;cursor:pointer;line-height:1.35;white-space:nowrap}
.top-pill:hover{border-color:var(--forest-line);background:var(--forest-soft);color:var(--forest-d)}
.tp-n{min-width:16px;height:16px;padding:0 4px;border-radius:999px;background:var(--gold);color:#fff;font-size:10px;font-weight:800;line-height:16px;text-align:center}
.tp-n[hidden]{display:none}
@media(max-width:719px){.std-badge{display:none}.top-pill{padding:4px 8px;font-size:12px}}
.std-badge{display:inline-flex;align-items:center;gap:6px;background:rgba(213,234,223,.7);color:var(--forest-d);border:1px solid var(--forest-line);border-radius:999px;padding:5px 12px;font-size:12.5px;font-weight:700;white-space:nowrap;line-height:1.4}
.std-badge::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--forest);flex:0 0 auto;box-shadow:0 0 0 3px rgba(30,58,95,.14)}
.top-search{max-width:1080px;margin:0 auto;padding:0 16px 10px;display:flex;flex-direction:column;gap:6px;position:relative}
.hsearch{position:relative;margin:0;width:100%}
.hsearch .bs-ic,.bs-ic{position:absolute;left:16px;top:50%;transform:translateY(-50%);color:var(--forest);display:flex;pointer-events:none;z-index:2}
.hsearch input{width:100%;min-height:50px;padding:12px 48px 12px 48px;font-size:16px;font-weight:600;line-height:1.4;border:2px solid var(--forest);border-radius:14px;background:#fff;color:var(--ink);font-family:inherit;outline:none;box-shadow:0 12px 30px -22px rgba(30,58,95,.75);-webkit-appearance:none;appearance:none}
.hsearch input::placeholder{color:#94A3B8;font-weight:500}
.hsearch input:focus{border-color:var(--forest-d);box-shadow:0 0 0 4px rgba(30,58,95,.16),0 12px 30px -22px rgba(30,58,95,.75)}
input[type=search]::-webkit-search-cancel-button,input[type=search]::-webkit-search-decoration{-webkit-appearance:none;display:none}
.bs-clear{position:absolute;right:9px;top:50%;transform:translateY(-50%);z-index:3;width:34px;height:34px;border:0;border-radius:50%;background:#E1E8F0;color:#4B5563;font-size:18px;font-weight:800;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;font-family:inherit}
.bs-clear:hover{background:#CDD8E4;color:#111827}
input:placeholder-shown ~ .bs-clear{display:none}
#qd,#gsd{display:none;position:absolute;top:calc(100% + 8px);left:0;right:0;z-index:60;background:#fff;border:1px solid var(--border);border-radius:14px;max-height:min(460px,72vh);overflow-y:auto;box-shadow:0 18px 44px -12px rgba(22,35,58,.24);padding:4px}
#qd a,#gsd a{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:10px 12px;text-decoration:none;color:var(--ink);border-radius:10px;font-size:14px;font-weight:600}
#qd a:hover,#gsd a:hover,#qd a.act,#gsd a.act{background:var(--forest-soft);color:var(--forest-d)}
#qd small,#gsd small{color:var(--muted);font-size:12px;font-weight:500;white-space:nowrap}
#qd .empty,#gsd .empty{display:flex;flex-direction:column;align-items:center;gap:5px;padding:16px 12px;text-align:center}
#qd .empty b,#gsd .empty b{font-size:13.5px;color:#334155}
#qd .empty small,#gsd .empty small{font-size:12px;color:var(--muted)}
#qd .empty-ic,#gsd .empty-ic{width:38px;height:38px;border-radius:12px;background:var(--forest-soft);border:1px solid var(--forest-line);display:flex;align-items:center;justify-content:center;font-size:17px}
#qd .syn-h,#gsd .syn-h{display:flex;align-items:center;gap:6px;padding:8px 10px 5px;font-size:12px;font-weight:800;color:var(--forest-d);letter-spacing:.01em;line-height:1.5}
#qd .syn-tag,#gsd .syn-tag{display:inline-flex;align-items:center;background:var(--forest);color:#fff;border-radius:999px;padding:1px 7px;font-size:12px;font-weight:800;line-height:1.7;white-space:nowrap;flex:0 0 auto}
#qd .syn-h em,#gsd .syn-h em{font-style:normal;font-weight:600;color:var(--muted);font-size:12px;margin-left:2px;white-space:nowrap}
#qd a.syn-card,#gsd a.syn-card{background:linear-gradient(90deg,#EDF3FA,#FFFFFF);border:1px solid var(--forest-line);margin:2px 0}
#qd a.syn-card:hover,#gsd a.syn-card:hover{background:var(--forest-bg);color:var(--forest-d)}
#qd a.syn-card b,#gsd a.syn-card b{color:var(--forest-d);font-weight:800}
#qd a.syn-more,#gsd a.syn-more{font-weight:700;color:var(--forest-d)}
#qd .syn-sep,#gsd .syn-sep{height:1px;background:var(--border);margin:7px 6px 3px}
#qd .syn-h2,#gsd .syn-h2{padding:6px 10px 3px;font-size:12px;font-weight:800;color:var(--muted);display:flex;align-items:baseline;gap:4px;flex-wrap:wrap}
#qd .syn-h2 b,#gsd .syn-h2 b{color:var(--forest-d)}
#qd .syn-msg,#gsd .syn-msg{padding:10px 12px;font-size:13px;line-height:1.6;color:#475569;background:#F8FAFC;border:1px dashed var(--border);border-radius:10px;margin:4px 2px}
#qd .syn-sug,#gsd .syn-sug{padding:6px 10px 4px;font-size:12.5px;color:var(--muted);line-height:1.9}
#qd a.sug,#gsd a.sug{display:inline-flex;justify-content:center;align-items:center;padding:3px 10px;margin:2px 3px 0 0;border-radius:999px;background:var(--forest-soft);border:1px solid var(--forest-line);color:var(--forest-d);font-size:12.5px;font-weight:700;line-height:1.5}
#qd a.sug:hover,#gsd a.sug:hover{background:var(--forest-bg)}
#qd a.sug small,#gsd a.sug small{font-size:12px;color:var(--muted);margin-left:4px}
#qd a.sug.near,#gsd a.sug.near{background:var(--forest);border-color:var(--forest-d);color:#fff}
#qd a.sug.near:hover,#gsd a.sug.near:hover{background:var(--forest-d)}
#qd a.sug.near small,#gsd a.sug.near small{color:rgba(255,255,255,.82)}
#qd .sug-h,#gsd .sug-h{font-size:12px;font-weight:800;color:var(--forest-d);padding:8px 10px 4px;letter-spacing:.01em}
#qd a.care-near,#gsd a.care-near{background:linear-gradient(90deg,#E9F1FA,#FFFFFF);border:1.5px solid #9AB6D6;margin:3px 0}
#qd a.care-near b,#gsd a.care-near b{color:var(--forest-d);font-weight:900}
#qd .syn-note,#gsd .syn-note{font-size:12px;font-weight:600;color:var(--muted);font-style:normal;margin-left:4px}
.syn-loc{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 10px 7px;margin:2px 0 4px;background:var(--forest-soft);border:1px solid var(--forest-line);border-radius:10px;font-size:12.5px;font-weight:800;color:var(--forest-d);line-height:1.4}
.syn-loc.off{background:#F8FAFC;border-color:var(--border);color:#475569}
.dl-tog,.dl-more{display:inline-flex;align-items:center;justify-content:center;border:1px solid var(--forest);background:#fff;color:var(--forest-d);border-radius:999px;padding:4px 11px;font-size:11.5px;font-weight:800;font-family:inherit;cursor:pointer;line-height:1.4;white-space:nowrap}
.dl-tog:hover,.dl-more:hover{background:var(--forest-bg)}
.dl-more{display:flex;width:calc(100% - 8px);margin:6px 4px 4px;padding:9px 12px;border-style:dashed;background:var(--forest-soft)}
/* 위치 바 */
.locbar{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;font-size:12.5px;line-height:1.4;min-height:30px}
.locbar .locbadge{display:inline-flex;align-items:center;gap:4px;border:1px solid var(--forest-line);background:var(--forest-soft);color:var(--forest-d);border-radius:999px;padding:5px 11px;font-weight:800;white-space:nowrap;max-width:100%}
.locbar .locbadge.on{background:linear-gradient(180deg,#294E7E,#1E3A5F);border-color:#152C4A;color:#fff;box-shadow:0 8px 18px -12px rgba(30,58,95,.9)}
.locbar .locbadge.off{background:#F1F5F9;border-color:#CBD5E1;color:#475569}
.locbar .locbadge b{font-weight:900}
.locbar .locpin{font-size:12px;line-height:1}
.locbar .loctog,.locbar .loctab,.locbar .locbtn{display:inline-flex;align-items:center;justify-content:center;gap:3px;min-height:32px;padding:5px 12px;border-radius:999px;font-family:inherit;font-size:12.5px;font-weight:800;line-height:1.3;cursor:pointer;text-decoration:none;white-space:nowrap;background:#fff;border:1.5px solid var(--forest);color:var(--forest-d)}
.locbar .loctog:hover,.locbar .loctab:hover{background:var(--forest-soft);border-color:var(--forest-d)}
.locbar .locbtn{background:linear-gradient(180deg,#294E7E,#1E3A5F);border-color:#152C4A;color:#fff;box-shadow:0 8px 18px -12px rgba(30,58,95,.9)}
.locbar .locbtn:hover{background:linear-gradient(180deg,#1E3A5F,#152C4A)}
.locbar .lochint{color:var(--muted);font-weight:600;font-size:12px}
.locbar .locmsg{display:inline-flex;align-items:center;gap:4px;font-weight:800;color:var(--forest-d)}
.locbar .locerr{flex:1 1 100%;color:#92400E;font-weight:600;font-size:12px}
/* 기본 타이포 */
h1{font-size:27px;margin:10px 0;letter-spacing:-.03em;line-height:1.3;font-weight:800}
h2{font-size:18px;font-weight:800;letter-spacing:-.02em;margin:36px 0 14px;display:flex;align-items:center;gap:8px;line-height:1.35}
h2::before{content:"";display:inline-block;width:4px;height:18px;border-radius:2px;background:var(--forest);flex:0 0 auto}
.h2-sub{font-size:12.5px;color:var(--muted);font-weight:600;letter-spacing:0}
.h1-sub{font-size:13px;font-weight:600;color:var(--muted);margin-left:8px;letter-spacing:0;vertical-align:2px}
.lead{color:var(--muted);margin:0 0 6px;font-size:15px;line-height:1.75;word-break:keep-all;overflow-wrap:anywhere}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.03em;color:var(--forest);margin:20px 0 0}
.crumb{font-size:13px;color:var(--muted);margin:-6px 0 14px;line-height:1.5;word-break:keep-all}
.crumb a{color:var(--forest-d);text-decoration:none;font-weight:600}.crumb a:hover{text-decoration:underline}
.note{font-size:12px;color:var(--muted);line-height:1.75}
.sub{font-size:12px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--border);border-radius:18px;padding:20px;margin:16px 0;box-shadow:var(--shadow)}
.badge{display:inline-flex;align-items:center;justify-content:center;background:var(--forest-bg);color:var(--forest-d);border-radius:999px;padding:3px 9px;font-size:12px;font-weight:700;white-space:nowrap;line-height:1.4;flex:0 0 auto}
.badge.ghost{background:#EEF2F7;color:var(--forest-d)}
.badge.cat-art{background:#8a5a7a;color:#fff}
.badge.cat-study{background:#2f5d8a;color:#fff}
.badge.cat-lang{background:#1f7a6c;color:#fff}
.badge.cat-math{background:#1E3A5F;color:#fff}
.badge.cat-job{background:#8a6430;color:#fff}
.badge.cat-it{background:#3f4f9a;color:#fff}
.badge.cat-etc{background:#6c726e;color:#fff}
.tag{display:inline-block;font-size:12px;border:1px solid var(--border);background:#F8FAFC;border-radius:5px;padding:1px 6px;margin:2px 3px 0 0;color:#475569;font-weight:600;line-height:1.5}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;border-radius:10px;padding:9px 16px;font-size:13.5px;font-weight:700;text-decoration:none;border:1px solid transparent;font-family:inherit;line-height:1.4;cursor:pointer}
.btn.teal{background:var(--forest);color:#fff;box-shadow:0 10px 18px -12px rgba(30,58,95,.9)}
.btn.teal:hover{background:var(--forest-d)}
.btn.ghost{background:#fff;color:var(--forest-d);border-color:var(--forest-line)}
.btn.ghost:hover{background:var(--forest-soft);border-color:var(--forest)}
.btn[disabled]{opacity:.5;cursor:not-allowed;box-shadow:none}
.empty{padding:26px 12px;text-align:center;color:var(--muted);font-size:13.5px;background:#fff;border:1px dashed var(--border);border-radius:14px;margin:8px 0;display:flex;flex-direction:column;align-items:center;gap:6px}
.empty[hidden]{display:none}
.empty b{font-size:14px;color:#334155}
.empty small{font-size:12.5px;color:var(--muted);line-height:1.6}
.empty-ic{width:40px;height:40px;border-radius:13px;background:var(--forest-soft);border:1px solid var(--forest-line);display:flex;align-items:center;justify-content:center;font-size:18px}
/* 푸터 */
footer{margin-top:46px;padding:18px 0 0;border-top:1px solid var(--border);font-size:12px;color:var(--muted);display:flex;justify-content:space-between;flex-wrap:wrap;align-items:center;gap:10px}
footer b{color:var(--forest-d);font-weight:700}
footer a{color:var(--muted);text-decoration:none;margin-left:12px}
footer a:hover{color:var(--forest-d)}
.ft-links{display:flex;flex-wrap:wrap;align-items:center;gap:2px 0}
.ft-links a[href^="mailto:"]{color:var(--forest-d);font-weight:600}
.ft-brand{flex:1 0 100%;display:flex;align-items:center;flex-wrap:wrap;gap:6px 8px;padding-top:10px;border-top:1px dashed var(--border)}
.ft-by{font-size:12px;font-weight:700;color:var(--muted);letter-spacing:.02em;white-space:nowrap;flex:0 0 auto}
footer .ft-jp{display:inline-flex;align-items:center;gap:7px;margin-left:0;padding:4px 10px 4px 8px;border:1px solid var(--border);border-radius:10px;background:#fff;line-height:1;transition:border-color .15s,background .15s}
footer .ft-jp:hover{border-color:var(--forest-line);background:var(--forest-soft)}
.ft-jp img{display:block;height:20px;width:auto}
.ft-go{font-size:12px;font-weight:700;color:var(--forest-d);white-space:nowrap}
/* 홈 */
.hero{padding:4px 0 0}
.hero .eyebrow{margin:16px 0 0}
.hero h1{font-size:32px;margin:6px 0 10px;letter-spacing:-.035em}
.hero .lead{max-width:760px;margin:0 0 10px}
.pqchips{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0 12px}
.pq{border:1px solid var(--border);background:#fff;color:#334155;border-radius:999px;padding:6px 12px;font-size:12.5px;font-weight:600;font-family:inherit;cursor:pointer;line-height:1.4}
.pq:hover{background:var(--forest-soft);border-color:var(--forest-line);color:var(--forest-d)}
.quick-stats{display:flex;flex-wrap:wrap;gap:4px 18px;margin:2px 0 6px;font-size:12.5px;color:var(--muted);font-weight:600;line-height:1.6}
.quick-stats b{color:#334155;font-weight:700}
.nearhome-wrap{margin:14px 0 4px}
.nearcard{background:linear-gradient(135deg,#EDF3FA,#FFFFFF);border:1px solid var(--forest-line);border-radius:16px;padding:13px 16px;box-shadow:var(--shadow)}
.nearcard-h{font-size:13px;color:var(--muted);font-weight:600;line-height:1.5}
.nearcard-h b{color:var(--forest-d);font-size:14.5px}
.nearlinks{display:flex;flex-wrap:wrap;gap:7px;margin-top:8px}
.nearlink{display:inline-flex;align-items:center;gap:5px;border:1px solid var(--border);background:#fff;border-radius:10px;padding:7px 11px;font-size:12.5px;font-weight:700;color:#334155;text-decoration:none;line-height:1.4;min-height:34px}
.nearlink:hover{border-color:var(--forest);color:var(--forest-d);background:var(--forest-soft)}
.nearlink.on{background:var(--forest);border-color:var(--forest);color:#fff}
.nearlink.on span{color:rgba(255,255,255,.85)}
.nearlink span{font-size:12px;font-weight:700;color:var(--forest-d)}
.nearlink.goto{border-style:dashed;color:var(--forest-d);background:var(--forest-bg)}
/* 내 위치 즉시 목록(AInstant) — 허브·홈에서 시·군·구 목록을 그 자리에서 펼침 */
.instant-wrap{margin:10px 0 6px}
.instant-wrap[hidden]{display:none}
.instant-banner{border-color:#9AB6D6;background:linear-gradient(135deg,#E4EDF8,#FFFFFF)}
.instant-banner .nmeta{font-size:12.5px;font-weight:700;color:var(--forest-d)}
/* 즉시 목록이 펼쳐진 허브에서는 히어로의 '📍 목포시 … 보기' 버튼이 배너·목록과 겹치므로 숨긴다 */
.instant-on .tab-cta{display:none}
/* 거리 배지(유치원·도서관 카드처럼 좌표가 있는 탭) */
.badge.dist{background:#E8F1FB;color:#1D4E89;border:1px solid #C6DCF3;font-weight:800}
.instant-inner{display:flex;flex-direction:column;min-width:0}
.instant-inner .controls{margin-top:10px}
.instant-loading{display:flex;flex-direction:column;gap:9px;padding:4px 0}
.instant-error{padding:16px;font-size:13px;line-height:1.6}
.instant-error b{display:block;color:var(--ink);font-size:14px}
.showcase{margin:22px 0 30px}
.sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap}
.sec-head h2{margin:0 0 12px}
.sec-head .sub{font-size:12px;color:var(--muted);font-weight:600}
.subjgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.subjcard{display:flex;flex-direction:column;gap:2px;background:#fff;border:1px solid var(--border);border-radius:15px;padding:14px 16px 12px;text-decoration:none;box-shadow:0 1px 2px rgba(22,35,58,.03);transition:transform .15s,border-color .15s,box-shadow .15s;min-width:0}
.subjcard:hover{transform:translateY(-1px);border-color:#9AB6D6;box-shadow:0 14px 28px -22px rgba(30,58,95,.7)}
.subjcard b{font-size:16px;font-weight:800;letter-spacing:-.01em}
.subjcard .sc-n{font-size:13px;font-weight:700;color:var(--forest-d)}
.subjcard .sc-go{font-size:12px;color:var(--muted);font-weight:600;margin-top:2px}
.quicklinks{display:flex;flex-wrap:wrap;gap:7px;margin:2px 0 20px}
.ql{display:inline-flex;align-items:center;gap:6px;padding:8px 13px;border-radius:999px;background:#fff;border:1px solid var(--border);font-size:13px;font-weight:700;text-decoration:none}
.ql:hover{border-color:var(--forest);color:var(--forest-d);background:var(--forest-soft)}
.ql span{font-weight:500;color:var(--muted);font-size:12px}
.ql.pri{background:var(--forest-soft);border-color:var(--forest-line);color:var(--forest-d)}
.sido-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px}
.sido-card{padding:14px 16px;text-decoration:none;display:block;border-radius:14px}
.sido-card:hover{border-color:var(--forest);background:#fff}
.sido-card .top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.sido-card .nm{font-weight:800;font-size:15px;color:var(--forest-d)}
.sido-card .cnt{font-size:13px;font-weight:700;white-space:nowrap}
.sido-card .bar{height:5px;border-radius:99px;background:#E5ECF5;margin:9px 0 7px;overflow:hidden}
.sido-card .bar i{display:block;height:100%;background:linear-gradient(90deg,var(--forest),#3C6CA5);border-radius:99px}
.sido-card .meta{font-size:12px;color:var(--muted)}
.sido-block{margin:16px 0 24px}
.sido-block h3{font-size:16px;margin:0 0 10px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
.sido-block h3 span{font-size:12.5px;font-weight:600;color:var(--muted)}
.sido-block h3 a{font-size:12px;font-weight:700;color:var(--forest-d);text-decoration:none;margin-left:auto}
.sido-block h3 a:hover{text-decoration:underline}
.region-grid{display:flex;flex-wrap:wrap;gap:8px}
.region-chip{display:inline-flex;align-items:baseline;gap:6px;padding:8px 13px;border-radius:10px;background:#fff;border:1px solid var(--border);text-decoration:none;font-size:13.5px;font-weight:700}
.region-chip:hover{border-color:var(--forest);background:var(--forest);color:#fff}
.region-chip:hover small{color:#E3EFE8}
.region-chip small{font-size:12px;font-weight:500;color:var(--muted)}
.region-chip.hide,.sido-block.hide{display:none}
.region-chip.pri{border-color:var(--forest-line);background:var(--forest-soft)}
.rfilter{position:relative;flex:1 1 220px;max-width:340px;min-width:180px}
.rfilter .bs-ic{left:12px}
.rfilter input{width:100%;padding:9px 12px 9px 36px;border:1px solid var(--border);border-radius:999px;font-size:13.5px;background:#fff;color:var(--ink);outline:none;font-family:inherit}
.rfilter input:focus{border-color:var(--forest);box-shadow:0 0 0 3px rgba(30,58,95,.12)}
.tools{display:flex;align-items:center;flex-wrap:wrap;gap:8px 10px;margin:0 0 12px}
#rcount{font-size:12px;color:var(--muted);font-weight:600;margin-left:auto}
.source-box{padding:20px 22px;margin-top:36px}
.source-box h2{font-size:16px;margin:0 0 8px}
.source-box h2::before{height:15px}
.source-box ul{margin:0;padding-left:18px}
.source-box li{font-size:13px;color:var(--muted);margin:3px 0}
.faq{display:flex;flex-direction:column;gap:8px;margin:12px 0 6px}
.faq details{border:1px solid var(--border);border-radius:16px;background:#fff;box-shadow:var(--shadow);overflow:hidden}
.faq summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:15px 18px;font-size:14px;font-weight:700;color:var(--ink);line-height:1.45}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:"+";flex:0 0 auto;width:22px;height:22px;border-radius:8px;background:var(--forest-soft);border:1px solid var(--forest-line);color:var(--forest-d);display:inline-flex;align-items:center;justify-content:center;font-size:15px;font-weight:700;line-height:1}
.faq details[open] summary::after{content:"−";background:var(--forest);border-color:var(--forest);color:#fff}
.faq details[open] summary{color:var(--forest-d)}
.faq-a{padding:0 18px 16px;font-size:13.5px;color:#334155;line-height:1.8}
.faq-a p{margin:0 0 6px}.faq-a p:last-child{margin-bottom:0}
.faq-a b{color:var(--ink)}
/* 지역 페이지 */
.region-head h1{font-size:clamp(24px,3.4vw,32px);margin:0 0 4px}
.region-head .summary{color:var(--muted);margin:0 0 14px;font-size:14.5px;line-height:1.7;word-break:keep-all}
.kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:14px 0 18px}
.kpi{position:relative;overflow:hidden;padding:13px 14px 12px 17px;border-radius:14px;background:#fff;border:1px solid var(--border);box-shadow:var(--shadow)}
.kpi::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--forest)}
.kpi .num{font-size:20px;font-weight:800;color:var(--forest-d);letter-spacing:-.02em;line-height:1.3}
.kpi .lbl{font-size:12px;color:var(--muted);font-weight:600}
/* 분야별 시세 차트 */
.chartcard{margin:14px 0 18px;padding:18px 20px 14px}
.chart-head{display:flex;align-items:baseline;justify-content:space-between;gap:6px 12px;flex-wrap:wrap;margin-bottom:10px}
.chart-head h2{margin:0;font-size:16px;display:flex;align-items:center;flex-wrap:wrap;gap:2px 6px}
.chart-head .sub{font-size:12px;color:var(--muted);font-weight:600}
.chart-row{display:grid;grid-template-columns:minmax(118px,1.05fr) minmax(90px,3fr) minmax(92px,auto);align-items:center;gap:10px;padding:7px 0;border-bottom:1px dashed #E8EEF6}
.chart-row:last-child{border-bottom:0}
.chart-lab{display:flex;align-items:center;gap:6px;flex-wrap:nowrap;min-width:0}
.chart-lab .badge{white-space:nowrap}
.chart-lab small{font-size:12px;color:var(--muted);font-weight:600;white-space:nowrap}
.chart-bar{position:relative;height:12px;border-radius:999px;background:#E8EEF6;overflow:hidden}
.chart-bar i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#9AB6D6,#294E7E 60%,#1E3A5F);min-width:6px}
.chart-val{text-align:right;font-size:13.5px;font-weight:800;color:var(--forest-d);white-space:nowrap}
.chart-val small{font-size:12px;font-weight:600;color:var(--muted);margin-left:3px}
.chart-note{font-size:12px;color:var(--muted);line-height:1.6;margin-top:6px}
/* 검색·필터 컨트롤 */
.controls{padding:16px 18px 14px}
.csearch{position:relative;display:block;margin:0 0 10px}
.csearch .bs-ic{left:15px}
.csearch input{width:100%;min-height:48px;padding:11px 44px 11px 46px;border:2px solid var(--forest);border-radius:14px;font-size:16px;font-weight:600;font-family:inherit;background:#fff;color:var(--ink);-webkit-appearance:none;appearance:none;outline:none;box-shadow:0 10px 26px -22px rgba(30,58,95,.7)}
.csearch input::placeholder{color:#94A3B8;font-weight:500}
.csearch input:focus{border-color:var(--forest-d);box-shadow:0 0 0 4px rgba(30,58,95,.16)}
.csearch .bs-clear{right:8px}
.ctl-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:0 0 10px}
.ctl-row select{padding:9px 12px;font-size:13.5px;font-weight:600;border:1px solid var(--border);border-radius:10px;background:#fff;color:var(--ink);font-family:inherit}
.toggle{display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#475569;font-weight:600;padding:0 2px;cursor:pointer}
.toggle input{width:16px;height:16px;accent-color:var(--forest)}
.creset{margin-left:auto;border:1px solid var(--forest-line);background:var(--forest-soft);color:var(--forest-d);border-radius:999px;padding:4px 11px;font-size:12px;font-weight:700;font-family:inherit;cursor:pointer;line-height:1.5}
.creset:hover{background:var(--forest-bg);border-color:var(--forest)}
.creset[hidden]{display:none}
.chiprow{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 8px}
.chiprow:last-child{margin-bottom:0}
.chip-l{font-size:12px;font-weight:800;color:var(--muted);margin-right:2px;white-space:nowrap}
.fbtn,.schip,.dchip{border:1px solid var(--border);background:#fff;color:#334155;padding:6px 12px;border-radius:999px;cursor:pointer;font-size:12.5px;font-weight:700;font-family:inherit;line-height:1.4;white-space:nowrap;min-height:34px}
.fbtn:hover,.schip:hover,.dchip:hover{border-color:var(--forest);color:var(--forest-d);background:var(--forest-soft)}
.fbtn.active,.fbtn.on{background:var(--forest);color:#fff;border-color:var(--forest);box-shadow:0 8px 16px -10px rgba(30,58,95,.8)}
.fbtn small{opacity:.75;font-weight:600;margin-left:3px}
.schip[aria-pressed="true"]{background:var(--forest-soft);color:var(--forest-d);border-color:var(--forest);box-shadow:inset 0 0 0 1px var(--forest)}
.schip[aria-pressed="true"]::before{content:"✓ "}
.dchip[aria-pressed="true"]{background:var(--forest);color:#fff;border-color:var(--forest);box-shadow:0 8px 16px -10px rgba(30,58,95,.8)}
.dchip small{opacity:.75;font-weight:600;margin-left:3px}
.dongrow{overflow-x:auto;flex-wrap:nowrap;padding-bottom:2px;scrollbar-width:none}
.dongrow::-webkit-scrollbar{display:none}
@media(min-width:720px){.dongrow{flex-wrap:wrap}}
.result-bar{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:12px 4px 10px;font-size:13px;color:var(--muted);flex-wrap:wrap}
.result-bar strong{color:var(--forest-d);font-size:14.5px}
.list{display:grid;grid-template-columns:minmax(0,1fr);gap:9px}
.ac-card{display:flex;flex-direction:column;background:#fff;border:1px solid var(--border);border-radius:15px;box-shadow:0 1px 2px rgba(22,35,58,.03);transition:border-color .15s,box-shadow .15s,transform .15s;min-width:0;animation:aa-fade .2s ease both}
.ac-card:hover{border-color:#9AB6D6;box-shadow:0 14px 28px -24px rgba(30,58,95,.7)}
.ac-main{display:block;width:100%;text-align:left;font:inherit;color:inherit;background:none;border:0;padding:13px 15px 9px;cursor:pointer;border-radius:15px 15px 0 0;min-width:0}
.ac-main:hover .ac-name{color:var(--forest-d)}
.ac-top{display:flex;align-items:flex-start;justify-content:space-between;gap:6px;flex-wrap:nowrap;margin-bottom:5px}
.ac-badges{display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0;flex:1 1 auto}
.ac-price{margin-left:auto;flex:0 0 auto;flex-shrink:0;align-self:flex-start;font-weight:800;color:var(--forest-d);font-size:14px;white-space:nowrap;line-height:1.6}
.ac-price.unknown{color:var(--soft);font-weight:600;font-size:12.5px}
.ac-name{font-size:16px;font-weight:800;letter-spacing:-.01em;line-height:1.35;word-break:keep-all;transition:color .12s}
.ac-meta{font-size:12.5px;color:var(--muted);margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ac-addr{font-size:12px;color:var(--soft);margin-top:1px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ac-acts{display:flex;align-items:center;gap:6px;padding:7px 12px 10px 13px;border-top:1px dashed #E8EEF6;flex-wrap:wrap}
.act-btn{display:inline-flex;align-items:center;gap:4px;border:1px solid var(--border);background:#fff;color:#475569;border-radius:999px;padding:5px 11px;font-size:12px;font-weight:700;font-family:inherit;cursor:pointer;line-height:1.4;white-space:nowrap;min-height:32px;transition:background .14s,border-color .14s,color .14s}
.act-btn:hover{border-color:var(--forest-line);background:var(--forest-soft);color:var(--forest-d)}
.act-btn.fav.on{background:var(--gold-soft);border-color:var(--gold);color:var(--gold-d)}
.act-btn.cmp.on{background:var(--forest);border-color:var(--forest);color:#fff}
.act-btn.go{margin-left:auto;border-color:var(--forest-line);color:var(--forest-d)}
.act-btn:disabled{opacity:.55;cursor:default}
.more-btn{display:block;width:100%;margin:14px 0 0;padding:13px;font-size:14px;font-weight:800;font-family:inherit;color:var(--forest-d);background:#fff;border:1.5px dashed var(--forest-line);border-radius:12px;cursor:pointer}
.more-btn:hover{background:var(--forest-soft)}
.loading{padding:26px 16px;text-align:center;color:var(--muted);font-size:13.5px}
/* 스켈레톤 */
.skcard{background:#fff;border:1px solid var(--border);border-radius:15px;padding:14px 15px;display:flex;flex-direction:column;gap:9px;box-shadow:var(--shadow);min-width:0}
.skl{display:block;height:12px;border-radius:999px;background:linear-gradient(90deg,#EEF2F6 0%,#F8FAFC 40%,#EEF2F6 80%);background-size:220% 100%;animation:aa-shimmer 1.2s linear infinite}
.skl.w30{width:30%}.skl.w45{width:45%}.skl.w60{width:60%}.skl.w75{width:75%}.skl.w90{width:90%}
.skl.thick{height:16px}
@keyframes aa-shimmer{0%{background-position:120% 0}100%{background-position:-120% 0}}
@keyframes aa-fade{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:none}}
.related{margin-top:34px;padding:18px 20px}
.related h2{font-size:15px;margin:0 0 10px}
.related h2::before{height:15px}
.related .region-grid a{display:inline-flex;align-items:baseline;gap:5px;padding:7px 12px;border-radius:9px;background:#fff;border:1px solid var(--border);text-decoration:none;font-size:13px;font-weight:700}
.related .region-grid a:hover{border-color:var(--forest);color:var(--forest-d);background:var(--forest-soft)}
.related .region-grid small{font-size:12px;font-weight:500;color:var(--muted)}
.related .sub-h{font-size:13px;font-weight:800;color:var(--forest-d);margin:16px 0 8px}
/* 상세 모달 */
dialog.detail{border:none;border-radius:20px;padding:0;width:min(660px,calc(100vw - 24px));max-height:min(90vh,860px);box-shadow:0 30px 80px -20px rgba(14,26,44,.45);color:var(--ink);background:#fff}
dialog.detail::backdrop{background:rgba(14,26,44,.5);-webkit-backdrop-filter:blur(3px);backdrop-filter:blur(3px)}
.dlg-inner{padding:0 22px 18px;overflow-y:auto;max-height:min(90vh,860px)}
.dlg-bar{position:sticky;top:0;z-index:6;display:flex;justify-content:flex-end;padding:10px 0 4px;background:#fff}
.dlg-close{border:1px solid var(--border);background:#fff;border-radius:999px;width:34px;height:34px;font-size:16px;line-height:1;cursor:pointer;color:var(--muted);flex:0 0 auto}
.dlg-close:hover{color:var(--ink);border-color:var(--forest)}
.dlg-name{font-size:21px;font-weight:900;letter-spacing:-.02em;margin:4px 40px 6px 0;line-height:1.3;word-break:keep-all}
.dlg-name::before{display:none}
.dlg-badges{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.dlg-price{font-size:15px;font-weight:800;color:var(--forest-d);margin:2px 0 10px}
.dlg-tools{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}
.dlg-tools .act-btn{font-size:12.5px;padding:6px 13px;min-height:36px}
.dlg-memo-l{display:block;font-size:12px;font-weight:800;color:var(--muted);margin:0 0 4px}
.dlg-memo{width:100%;border:1px solid var(--border);border-radius:10px;padding:9px 11px;font:inherit;font-size:13px;background:#F8FAFC;color:var(--ink);resize:vertical;min-height:44px}
.dlg-memo:focus{outline:none;border-color:var(--forest);background:#fff;box-shadow:0 0 0 3px rgba(30,58,95,.12)}
.dlg-section-t{font-size:13px;font-weight:800;color:var(--forest-d);margin:16px 0 6px;letter-spacing:.01em}
table.tbl{width:100%;border-collapse:collapse;font-size:13.5px}
table.tbl th,table.tbl td{padding:9px 8px;border-bottom:1px solid #E6EDF5;text-align:left;vertical-align:top}
table.tbl th{width:34%;color:var(--muted);font-weight:600;background:#F8FAFC}
table.fee td:last-child{text-align:right;font-weight:800;color:var(--forest-d);white-space:nowrap}
table.fee th{background:transparent;width:auto;color:var(--muted);font-weight:600}
.guide,.checklist{margin:10px 0 0;border:1px solid var(--border);border-radius:12px;background:#F8FAFC;overflow:hidden}
.guide summary,.checklist summary{list-style:none;cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:11px 13px;font-size:13px;font-weight:800;color:var(--forest-d);line-height:1.45}
.guide summary::-webkit-details-marker,.checklist summary::-webkit-details-marker{display:none}
.guide summary::after,.checklist summary::after{content:"+";flex:0 0 auto;width:20px;height:20px;border-radius:7px;background:#fff;border:1px solid var(--forest-line);display:inline-flex;align-items:center;justify-content:center;font-weight:700}
.guide[open] summary::after,.checklist[open] summary::after{content:"−";background:var(--forest);color:#fff;border-color:var(--forest)}
.guide summary span{font-size:12px;font-weight:600;color:var(--muted);margin-left:auto;margin-right:4px}
.guide ul{margin:0;padding:0 14px 12px 30px;font-size:12.5px;color:#475569;line-height:1.7}
.guide li{margin:3px 0}
.guide b,.checklist b{color:var(--ink)}
.checklist ol{margin:0;padding:0 14px 12px 32px;font-size:12.5px;color:#475569;line-height:1.7}
.checklist li{margin:4px 0}
.dlg-actions{display:flex;flex-wrap:wrap;gap:7px;margin:14px 0 0}
.dlg-actions .btn{padding:8px 13px;font-size:12.5px}
.dlg-note{font-size:12px;color:var(--muted);margin-top:12px;line-height:1.65}
/* 비교함 하단 바·모달 */
.ctray{position:fixed;left:0;right:0;bottom:14px;z-index:220;display:flex;justify-content:center;padding:0 12px;pointer-events:none}
.ctray[hidden]{display:none}
.ctray-in{pointer-events:auto;display:flex;align-items:center;justify-content:space-between;gap:10px 12px;flex-wrap:wrap;width:min(880px,100%);background:rgba(255,255,255,.94);-webkit-backdrop-filter:saturate(180%) blur(16px);backdrop-filter:saturate(180%) blur(16px);border:1px solid var(--forest-line);border-radius:16px;padding:10px 12px 10px 16px;box-shadow:0 20px 46px -18px rgba(22,35,58,.42)}
.ctray-info{display:flex;align-items:center;gap:8px 10px;flex-wrap:wrap;min-width:0;flex:1}
.ctray-info>b{font-size:13px;font-weight:800;color:var(--ink);white-space:nowrap}
.ctray-info>b span{color:var(--forest-d)}
.ctray-chips{display:flex;flex-wrap:wrap;gap:6px;min-width:0}
.tchip{display:inline-flex;align-items:center;gap:4px;background:var(--forest-soft);border:1px solid var(--forest-line);color:var(--forest-d);border-radius:999px;padding:3px 4px 3px 10px;font-size:12px;font-weight:700;max-width:230px;line-height:1.4}
.tchip button{border:0;background:var(--forest-bg);color:var(--forest-d);width:18px;height:18px;border-radius:50%;font-size:12px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;font-family:inherit;padding:0;flex:0 0 auto}
.tchip button:hover{background:var(--forest);color:#fff}
.ctray-acts{display:flex;gap:8px;flex:0 0 auto;margin-left:auto}
.ctray .btn{padding:8px 14px;font-size:13px}
.cmodal{position:fixed;inset:0;z-index:300;display:flex;align-items:center;justify-content:center;padding:16px}
.cmodal[hidden]{display:none}
.cmodal-bg{position:absolute;inset:0;background:rgba(14,26,44,.5);-webkit-backdrop-filter:blur(3px);backdrop-filter:blur(3px)}
.cmodal-panel{position:relative;background:#fff;border-radius:20px;width:min(1000px,100%);max-height:88vh;display:flex;flex-direction:column;box-shadow:0 30px 80px -20px rgba(14,26,44,.55);overflow:hidden;border:1px solid var(--border)}
.cmodal-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:14px 16px 12px 18px;border-bottom:1px solid var(--border);background:linear-gradient(180deg,#EDF3FA,#fff)}
.cmodal-head h3{margin:0;font-size:16px;font-weight:800;letter-spacing:-.01em}
.cmodal-n{font-size:12px;font-weight:700;color:var(--forest-d);background:var(--forest-bg);border-radius:999px;padding:1px 8px;margin-left:4px}
.cmodal-x{width:32px;height:32px;border-radius:10px;border:1px solid var(--border);background:#fff;color:var(--ink);font-size:14px;cursor:pointer;font-family:inherit;line-height:1;flex:0 0 auto}
.cmodal-x:hover{background:var(--forest-bg);border-color:var(--forest-line)}
.cmodal-body{padding:14px 16px 18px;overflow-y:auto}
.cmodal-sub{margin:0 0 12px;font-size:12.5px;color:var(--muted);font-weight:600;line-height:1.6}
.cmpgrid{display:grid;grid-template-columns:repeat(var(--n,2),minmax(0,1fr));gap:10px}
.cmpcol{position:relative;border:1px solid var(--border);border-radius:14px;padding:13px 13px 11px;background:#fff;min-width:0}
.cmpcol.best{border:2px solid var(--forest);background:linear-gradient(180deg,#EDF3FA,#fff);box-shadow:0 14px 30px -22px rgba(30,58,95,.8)}
.best-badge{position:absolute;top:-9px;right:10px;background:var(--forest);color:#fff;font-size:12px;font-weight:800;border-radius:999px;padding:2px 9px;line-height:1.5;box-shadow:0 6px 12px -6px rgba(30,58,95,.9)}
.cmp-col-h .h{font-size:14.5px;line-height:1.35;display:block;word-break:keep-all;overflow-wrap:anywhere;font-weight:800;color:var(--ink);text-decoration:none}
.cmp-col-h .h:hover{color:var(--forest-d);text-decoration:underline}
.cmp-hosp-sub{display:flex;align-items:center;gap:4px 5px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:3px}
.cmp-price{margin:8px 0 8px;padding-bottom:8px;border-bottom:1px dashed var(--border)}
.cmp-price b{font-size:19px;font-weight:800;color:var(--forest-d);letter-spacing:-.02em;line-height:1.3}
.cmp-price .sub{font-size:12px}
.cmp-dl{margin:0;display:flex;flex-direction:column;gap:7px}
.cmp-dl>div{min-width:0}
.cmp-dl dt{font-size:12px;font-weight:700;color:var(--muted);letter-spacing:.02em;margin:0 0 2px}
.cmp-dl dd{margin:0;font-size:12.5px;font-weight:600;color:var(--ink);line-height:1.5;word-break:keep-all;overflow-wrap:anywhere}
.cmp-dl dd .sub{display:block;margin-top:2px;font-size:12px;font-weight:500}
.cmp-dl dd a.vlink{color:var(--forest);font-weight:700;text-decoration:none;font-size:12px}
.cmp-dl dd a.vlink:hover{text-decoration:underline}
.tel{color:var(--forest-d);font-weight:700;text-decoration:none}
.tel:hover{text-decoration:underline}
.maplinks{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.mbtn{display:inline-flex;align-items:center;border:1px solid var(--forest-line);background:var(--forest-soft);color:var(--forest-d);border-radius:8px;padding:4px 8px;font-size:12px;font-weight:700;text-decoration:none;line-height:1.4;white-space:nowrap;font-family:inherit;cursor:pointer}
.mbtn:hover{background:var(--forest-bg)}
.mbtn.on{background:var(--forest);border-color:var(--forest);color:#fff}
.mini-x{margin-left:6px;border:0;background:none;padding:0;font:inherit;font-size:12px;font-weight:700;color:var(--muted);text-decoration:underline;cursor:pointer}
.mini-x:hover{color:var(--bad)}
.cmp-foot{display:flex;justify-content:flex-end;margin-top:12px}
/* 찜 목록 */
.favlist{display:flex;flex-direction:column;gap:10px}
.favitem{border:1px solid var(--border);border-radius:14px;padding:13px 15px 12px;background:#fff;min-width:0}
.fav-top{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.fav-badges{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.fav-del{border:1px solid var(--border);background:#fff;color:var(--muted);border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700;font-family:inherit;cursor:pointer;line-height:1.5}
.fav-del:hover{border-color:var(--bad-line);color:var(--bad);background:var(--bad-bg)}
.fav-name{display:block;margin:7px 0 2px;font-size:16px;font-weight:800;letter-spacing:-.01em;color:var(--ink);text-decoration:none;line-height:1.35;word-break:keep-all}
.fav-name:hover{color:var(--forest-d);text-decoration:underline}
.fav-meta{font-size:12px;color:var(--muted);font-weight:600;line-height:1.55;margin-bottom:7px}
.fav-note{width:100%;border:1px solid var(--border);border-radius:10px;padding:8px 10px;font:inherit;font-size:13px;background:#F8FAFC;color:var(--ink);resize:vertical;min-height:44px}
.fav-note:focus{outline:none;border-color:var(--forest);background:#fff;box-shadow:0 0 0 3px rgba(30,58,95,.12)}
.fav-acts{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin-top:8px}
/* 찜 모달 5탭 구분 칩·배지 */
.fav-chips{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
.fav-chip{display:inline-flex;align-items:center;gap:4px;border:1px solid var(--border);background:#fff;color:#334155;border-radius:999px;padding:5px 11px;font-size:12px;font-weight:800;font-family:inherit;cursor:pointer;line-height:1.4;min-height:32px;white-space:nowrap}
.fav-chip:hover{border-color:var(--forest);color:var(--forest-d);background:var(--forest-soft)}
.fav-chip.on{background:var(--forest);border-color:var(--forest);color:#fff}
.fav-chip small{font-weight:700;opacity:.8}
.ftype{display:inline-flex;align-items:center;gap:3px;border-radius:999px;padding:2px 8px;font-size:12px;font-weight:800;line-height:1.6;white-space:nowrap;color:#fff;border:1px solid transparent}
.ftype.ft-academy{background:#1E3A5F}
.ftype.ft-schools{background:#1D4ED8}
.ftype.ft-kids{background:#DB2777}
.ftype.ft-library{background:#0369A1}
.ftype.ft-care{background:#15803D}
.ftype.ft-dolbom{background:#C2410C}
.ftype.ft-safety{background:#B45309}
/* 토스트 */
.toast{position:fixed;left:50%;bottom:28px;transform:translate(-50%,14px);background:#16233B;color:#fff;font-size:13px;font-weight:700;padding:10px 18px;border-radius:999px;box-shadow:0 16px 34px -12px rgba(14,26,44,.6);opacity:0;pointer-events:none;transition:opacity .2s,transform .2s;z-index:400;white-space:nowrap;max-width:calc(100vw - 32px);overflow:hidden;text-overflow:ellipsis}
.toast.show{opacity:1;transform:translate(-50%,0)}
/* 비교함이 떠 있을 때는 토스트를 비교함 위로 */
body.has-tray .toast{bottom:106px}
/* 모바일 하단 5탭 */
.mnav{display:none}
@media(max-width:719px){
 body{padding-bottom:68px}
 body.modal-open .mnav,body.has-tray .mnav{display:none}
 .mnav{position:fixed;left:0;right:0;bottom:0;z-index:230;display:flex;justify-content:space-around;align-items:stretch;gap:2px;background:rgba(255,255,255,.95);-webkit-backdrop-filter:saturate(180%) blur(16px);backdrop-filter:saturate(180%) blur(16px);border-top:1px solid rgba(226,232,241,.95);box-shadow:0 -10px 26px -22px rgba(22,35,58,.5);padding:5px 4px calc(5px + env(safe-area-inset-bottom,0px))}
 .mnav a{position:relative;flex:1 1 0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;padding:5px 2px;border-radius:11px;text-decoration:none;color:#5A6980;font-size:10.5px;font-weight:700;line-height:1.25;white-space:nowrap}
 .mnav a .mni{font-size:17px;line-height:1.15}
 .mnav a.on{color:var(--forest-d);background:var(--forest-soft)}
 .mn-badge{position:absolute;top:2px;right:calc(50% - 22px);min-width:16px;height:16px;padding:0 4px;border-radius:999px;background:var(--gold);color:#fff;font-size:9.5px;font-weight:800;line-height:16px;text-align:center}
 .mn-badge[hidden]{display:none}
 .wrap{--pad:16px;padding-bottom:92px}
 .ctray{bottom:calc(66px + env(safe-area-inset-bottom,0px))}
 body.has-tray .toast{bottom:156px}
}
@media(min-width:560px){.subjgrid{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(min-width:720px){.kpis{grid-template-columns:repeat(4,minmax(0,1fr))}.hero h1{font-size:34px}}
@media(min-width:900px){.subjgrid{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:640px){
 .cmodal{padding:0;align-items:flex-end}
 .cmodal-panel{width:100%;max-height:90vh;border-radius:18px 18px 0 0}
 .cmpgrid{grid-auto-flow:column;grid-template-columns:none;grid-auto-columns:minmax(232px,78%);overflow-x:auto;padding:4px 2px 6px;scroll-snap-type:x mandatory}
 .cmpcol{scroll-snap-align:start}
 .ctray{bottom:8px;padding:0 8px}
 .ctray-in{padding:10px 10px 10px 12px;gap:8px}
 .ctray-acts{width:100%}
 .ctray-acts .btn{flex:1}
 .ctray-info>b{width:100%}
}
@media(max-width:480px){
 .wrap{--pad:14px;padding:0 var(--pad) 54px}
 header.top{margin-bottom:14px}
 .top-in{padding:9px 14px 4px;gap:8px}
 .top-search{padding:0 14px 8px}
 .top-link{display:none}
 h1{font-size:22px}
 .hero h1{font-size:25px}
 .brand{font-size:15px;gap:7px}
 .brand .logo{width:24px;height:24px;border-radius:8px}
 .std-badge{font-size:12px;padding:4px 10px}
 .card{padding:14px 12px;border-radius:15px}
 .kpi .num{font-size:18px}
 .hsearch input,.csearch input{font-size:16px;min-height:48px;padding:11px 42px 11px 42px;border-radius:13px}
 .hsearch .bs-ic,.bs-ic{left:14px}
 .csearch .bs-ic{left:13px}
 .chart-row{grid-template-columns:max-content minmax(44px,1fr) max-content;gap:8px}
 .chart-val{font-size:12px}
 .chart-lab .badge{font-size:12px;padding:2px 7px}
 .ac-name{font-size:15px}
 .ac-main{padding:12px 13px 8px}
 .act-btn{padding:5px 9px;font-size:12px}
 .dlg-inner{padding:0 14px 14px}
 .dlg-bar{padding:8px 0 4px}
 .dlg-name{font-size:18px}
 .h1-sub{display:block;margin-left:0;margin-top:2px;font-size:12.5px}
 .locbar{font-size:12px}
 .locbar .loctog,.locbar .loctab,.locbar .locbtn{min-height:30px;padding:4px 10px;font-size:12px}
 .locbar .locbadge{padding:4px 9px;font-size:12px}
 .quick-stats{gap:2px 12px;font-size:12px}
 .sido-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
 .sido-card{padding:12px}
 .subjcard{padding:12px 13px 10px}
 .cq a.sug,#qd a.sug,#gsd a.sug{font-size:12px}
}
@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
/* 커스텀 셀렉트 피커(APicker) — 네이티브 select 숨김 + 흰색 바텀시트(모바일)/모달(데스크톱) */
.sr-only{position:absolute!important;width:1px!important;height:1px!important;padding:0!important;margin:-1px!important;overflow:hidden!important;clip:rect(0 0 0 0)!important;clip-path:inset(50%)!important;white-space:nowrap!important;border:0!important}
select.apick-native,.apick-native{position:absolute!important;width:1px!important;height:1px!important;padding:0!important;margin:-1px!important;border:0!important;opacity:0!important;pointer-events:none!important;overflow:hidden!important;clip:rect(0 0 0 0)!important;clip-path:inset(50%)!important;white-space:nowrap!important}
.ctl-row select.apick-native{padding:0!important}
.apick-btn{display:inline-flex;align-items:center;gap:8px;min-height:44px;max-width:100%;border:1.5px solid var(--border);border-radius:12px;background:#fff;padding:5px 10px 5px 7px;font-family:inherit;font-size:13.5px;font-weight:800;color:var(--ink);cursor:pointer;box-shadow:0 1px 2px rgba(22,35,58,.04);transition:border-color .15s,box-shadow .15s,background .15s;text-align:left;line-height:1.3}
.apick-btn:hover:not(:disabled){border-color:var(--forest);background:var(--forest-soft)}
.apick-btn:focus-visible{outline:none;border-color:var(--forest);box-shadow:0 0 0 3px rgba(30,58,95,.16)}
.apick-btn:disabled{opacity:.55;cursor:not-allowed}
.apick-ic{flex:0 0 auto;width:30px;height:30px;border-radius:9px;background:var(--forest-soft);border:1px solid var(--forest-line);display:inline-flex;align-items:center;justify-content:center;font-size:15px;line-height:1;margin-left:0}
.apick-tx{display:flex;flex-direction:column;gap:0;min-width:0;flex:1}
.apick-lab{display:block;font-size:12px;font-weight:800;color:var(--muted);letter-spacing:.01em;line-height:1.35}
.apick-val{display:block;font-size:13.5px;font-weight:800;color:var(--ink);line-height:1.35;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:190px}
.apick-arrow{flex:0 0 auto;font-size:12px;font-weight:800;color:var(--forest-d);line-height:1;margin:0 2px 0 1px}
.apick-modal{z-index:330}
.apick-modal .apick-panel{width:min(460px,100%);max-height:min(86vh,680px);border-radius:20px;overflow:hidden;animation:apick-pop .18s ease-out}
.apick-grip{display:none;width:42px;height:4px;border-radius:999px;background:#CBD7E5;margin:8px auto 0;flex:0 0 auto}
.apick-head{background:linear-gradient(180deg,var(--forest-soft),#fff);padding-top:12px;padding-bottom:12px}
.apick-head h3{margin:0;font-size:16px;font-weight:800;letter-spacing:-.01em}
.apick-note{margin:0;padding:10px 18px 4px;font-size:12px;font-weight:600;color:var(--muted);line-height:1.55;background:#fff;flex:0 0 auto}
.apick-list{flex:1 1 auto;min-height:120px;overflow-y:auto;-webkit-overflow-scrolling:touch;overscroll-behavior:contain;background:#F2F5FA;padding:10px 12px 14px;display:flex;flex-direction:column;gap:7px}
.apick-item{display:flex;align-items:center;gap:10px;width:100%;min-height:58px;border:1.5px solid var(--border);border-radius:13px;background:#fff;padding:9px 11px;text-align:left;font-family:inherit;cursor:pointer;color:var(--ink);box-shadow:0 1px 2px rgba(22,35,58,.03);flex:0 0 auto;transition:border-color .12s,background .12s}
.apick-item:hover{border-color:var(--forest);background:#F7FAFD}
.apick-item:focus-visible{outline:none;border-color:var(--forest);box-shadow:0 0 0 3px rgba(30,58,95,.16)}
.apick-item.on{border:2px solid var(--forest);background:var(--forest-soft)}
.apick-item:disabled{opacity:.45;cursor:not-allowed}
.apick-item-ic{flex:0 0 auto;width:36px;height:36px;border-radius:11px;background:var(--forest-soft);border:1px solid var(--forest-line);display:inline-flex;align-items:center;justify-content:center;font-size:17px;line-height:1}
.apick-item.on .apick-item-ic{background:#fff}
.apick-item-main{display:flex;flex-direction:column;gap:2px;min-width:0;flex:1}
.apick-item-name{font-size:15px;font-weight:800;line-height:1.35;color:var(--ink);word-break:keep-all;overflow-wrap:anywhere}
.apick-item-sub{font-size:12px;font-weight:600;color:var(--muted);line-height:1.4}
.apick-check{flex:0 0 auto;width:22px;height:22px;border-radius:50%;background:var(--forest);color:#fff;font-size:12px;font-weight:800;display:none;align-items:center;justify-content:center}
.apick-item.on .apick-check{display:inline-flex}
@keyframes apick-pop{from{opacity:.5;transform:translateY(8px) scale(.98)}to{opacity:1;transform:none}}
@keyframes apick-up{from{transform:translateY(26px)}to{transform:none}}
@media(max-width:640px){
 .apick-modal{padding:0;align-items:flex-end}
 .apick-modal .apick-panel{width:100%;max-height:88vh;border-radius:20px 20px 0 0;animation:apick-up .2s ease-out}
 .apick-grip{display:block}
 .apick-btn{min-height:46px}
 .apick-val{max-width:158px}
 .apick-item{min-height:60px}
 .apick-list{padding-bottom:calc(16px + env(safe-area-inset-bottom,0px))}
}
"""

# ---------------------------------------------------------------------------
# 브랜드·아이콘
# ---------------------------------------------------------------------------
# 열린 책 + 학사모 SVG 로고 (텍스트 없음)
LOGO_SVG = ('<svg class="logo-svg" viewBox="0 0 48 48" width="34" height="34" aria-hidden="true" focusable="false">'
            '<rect x="1" y="1" width="46" height="46" rx="12" fill="#1D4ED8"/>'
            '<path d="M24 6 42 13 24 20 6 13z" fill="#FCD34D"/>'
            '<path d="M15 16.6v4.6c0 2.1 4 3.8 9 3.8s9-1.7 9-3.8v-4.6l-9 3.4z" fill="#F59E0B"/>'
            '<path d="M40 14v8.6" stroke="#FDE68A" stroke-width="2" stroke-linecap="round"/>'
            '<circle cx="40" cy="23.6" r="2.1" fill="#FDE68A"/>'
            '<path d="M8 28.6c5.1-2.6 10.6-2.6 16 .3 5.4-2.9 10.9-2.9 16-.3v10.2c-5.1-2.4-10.6-2.4-16 .3-5.4-2.7-10.9-2.7-16-.3z" fill="#FFFFFF"/>'
            '<path d="M24 28.9v10.2" stroke="#1D4ED8" stroke-width="1.8"/>'
            '<path d="M11.5 31.6c3.2-1.2 6.6-1.2 9.8.1M11.5 35.1c3.2-1.2 6.6-1.2 9.8.1M26.6 31.7c3.2-1.3 6.6-1.3 9.8-.1M26.6 35.2c3.2-1.3 6.6-1.3 9.8-.1" stroke="#BFDBFE" stroke-width="1.4" stroke-linecap="round" fill="none"/></svg>')
BRAND = f'<a class="brand" href="/">{LOGO_SVG}<span>우리동네<em>좋은학원</em></span></a>'

TOP_PILLS = ('<div class="top-pills"><button type="button" class="top-pill" data-open-favs="1">★ 찜 <span class="tp-n" data-fav-count hidden></span></button>'
             '<button type="button" class="top-pill" data-open-compare="1">⚖️ 비교 <span class="tp-n" data-cmp-count hidden></span></button></div>')

SEARCH_ICON = ('<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" '
               'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/>'
               '<path d="M20 20l-3.6-3.6"/></svg>')

# 서브페이지 공통 헤더 검색창(#gs/#gsd) — 공용 모듈 /js/search.js 사용
SEARCH_BOX = r"""<div class="hsearch" role="search"><span class="bs-ic"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/></svg></span><input id="gs" type="search" placeholder="지역·학원·학교·도서관 검색 (예: 목포 수학, 목포고, 태권도)" autocomplete="off" aria-label="지역·과목·동네 검색" aria-controls="gsd" aria-expanded="false"><button type="button" class="bs-clear" data-clear="gs" aria-label="검색어 지우기">×</button><div id="gsd" role="listbox" aria-label="검색 결과"></div></div>
<script>(function(){const i=document.getElementById('gs'),d=document.getElementById('gsd');let comp=false,act=-1;
const L=()=>[...d.querySelectorAll('a')];
function open(t){if(!t){d.style.display='none';i.setAttribute('aria-expanded','false');return}d.innerHTML=t;act=-1;d.style.display='block';i.setAttribute('aria-expanded','true')}
function mark(){const ls=L();if(!ls.length){act=-1;return}act=(act+ls.length)%ls.length;ls.forEach((a,k)=>a.classList.toggle('act',k===act));try{ls[act].scrollIntoView({block:'nearest'})}catch(e){}}
function uni(q,mx,smx){var a='';var p1=window.ASearch?window.ASearch.load().then(function(){ a=window.ASearch.results(q,mx)||''; if(a.indexOf('검색 결과가 없습니다')>=0) a=''; }):Promise.resolve();
 var p2=window.AHub?window.AHub.load():Promise.resolve();
 return Promise.all([p1,p2]).then(function(){ if(q!==i.value.trim()) return;
  var b=window.AHub?window.AHub.results(q,smx):'';
  if(b){ var an=window.ASearch&&window.ASearch.analyze?window.ASearch.analyze(q):null; var nf=b.indexOf('이름으로 찾기')>=0 && !(an&&an.kws&&an.kws.length); open(nf? b+(a?'<div class="syn-sep"></div>'+a:'') : ((a?a+'<div class="syn-sep"></div>':'')+b)); return; }
  if(a){ open(a); return; }
  open('<div class="empty"><span class="empty-ic" aria-hidden="true">🔍</span><b>검색 결과가 없습니다</b><small>지역·학교·학원·도서관 이름이나 과목을 적어 보세요. 예) 목포 수학, 목포고, 태권도</small></div>'+(window.ASearch?window.ASearch.suggest():''));
 });}
function show(){const q=i.value.trim();if(!window.ASearch){open('');return}
 if(!q){Promise.all([window.ASearch.load(),window.AHub?window.AHub.load():Promise.resolve()]).then(function(){ if(!i.value.trim()) open(window.ASearch.suggest()+(window.AHub?'<div class="syn-sep"></div>'+window.AHub.suggest():'')); });return}
 uni(q,12,8);}
i.addEventListener('focus',()=>{window.ASearch&&window.ASearch.load().then(()=>{if(window.AHub)window.AHub.load();if(!i.value.trim())show()})});
i.addEventListener('compositionstart',()=>{comp=true});i.addEventListener('compositionend',()=>{comp=false;show()});
i.addEventListener('input',e=>{if(comp||e.isComposing)return;show()});i.addEventListener('search',show);
window.addEventListener('ageo',()=>{if(d.style.display==='block')show();});
i.addEventListener('keydown',e=>{if(e.key==='ArrowDown'){e.preventDefault();mark()}else if(e.key==='ArrowUp'){e.preventDefault();act=act<=0?L().length-1:act-1;const ls=L();ls.forEach((a,k)=>a.classList.toggle('act',k===act));try{ls[act]&&ls[act].scrollIntoView({block:'nearest'})}catch(_){}}else if(e.key==='Enter'){const ls=L(),a=act>=0?ls[act]:ls[0];if(a){e.preventDefault();location.href=a.getAttribute('href')}}else if(e.key==='Escape'){e.preventDefault();open('')}});
document.addEventListener('click',e=>{if(!i.contains(e.target)&&!d.contains(e.target))open('')})})();</script>"""


# ---------------------------------------------------------------------------
# 2026-12-31 SEO — 지역 페이지 정적 HTML(시설 이름 목록 + 조건부 빈 결과 문구)
# ---------------------------------------------------------------------------
SSR_REGION_N = 20
SSR_CSS = (
    ".ssr-facilities{margin:14px 0 6px}"
    ".ssr-title{font-size:17px;font-weight:800;margin:0 0 10px;letter-spacing:-.02em;color:var(--ink)}"
    ".ssr-ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}"
    ".ssr-ul li{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 10px;padding:10px 13px;border:1px solid var(--border);border-radius:12px;background:var(--card)}"
    ".ssr-link{font-size:15.5px;font-weight:700;color:var(--ink);text-decoration:none;overflow-wrap:anywhere}"
    ".ssr-link:hover{color:var(--forest-d);text-decoration:underline}"
    ".ssr-sub{font-size:13.5px;color:var(--muted);overflow-wrap:anywhere}"
    ".ssr-foot{margin:10px 0 0;font-size:13px;color:var(--muted)}"
)


def ssr_region_block(path: str, slug: str, sigungu: str, label: str, items: list, empty_head: str, empty_sub: str):
    """지역 페이지 정적 HTML — (시설 목록 블록, 빈 결과 문구 HTML) 을 돌려준다.

    · items: [(이름, 상세 해시 id, 한 줄 설명), ...] — 이미 기본 정렬 순서.
    · 결과가 있을 때: 상위 SSR_REGION_N곳을 같은 페이지 해시 상세 링크(#{id})로 정적 HTML에 넣고,
      빈 결과 문구(#empty)는 텍스트 없이 둔다(JS가 필터로 0곳일 때 채워 넣는다).
    · 결과가 0곳일 때: 목록 블록 없이 #empty 문구를 보이게 출력한다.
    """
    if not items:
        empty_html = f'<div class="empty" id="empty" style="display:flex"><strong>{E(empty_head)}</strong>{E(empty_sub)}</div>'
        return "", empty_html
    shown = items[:SSR_REGION_N]
    rows = []
    for nm, rid, meta in shown:
        href = f"/{path}/{slug}.html#" + urllib.parse.quote(str(rid), safe="")
        rows.append(
            f'<li><a class="ssr-link" href="{E(href)}">{E(nm)}</a>'
            + (f'<span class="ssr-sub">{E(meta)}</span>' if meta else "")
            + "</li>")
    total = len(items)
    block = (
        f'<section class="card ssr-facilities no-js-only" id="ssrList" aria-label="{E(sigungu)} {E(label)} 목록">'
        f'<h2 class="ssr-title">{E(sigungu)} {E(label)} {total:,}곳 <span class="ssr-sub">· 상위 {len(shown)}곳 이름과 상세 링크</span></h2>'
        f'<ul class="ssr-ul">{"".join(rows)}</ul>'
        f'<p class="ssr-foot">전체 {total:,}곳은 위 검색·필터에서 찾아볼 수 있습니다.</p></section>'
    )
    empty_html = '<div class="empty" id="empty" style="display:none"></div>'
    return block, empty_html


def head_html(title: str, desc: str, canonical: str, json_ld: str = "", robots: str = "index,follow") -> str:
    ads = adsense_head_tag()
    can = f'<link rel="canonical" href="{E(canonical)}">' if canonical else ""
    ogurl = f'<meta property="og:url" content="{E(canonical)}">' if canonical else ""
    ogimg = E(f"{SITE_URL}/{OG_IMAGE_NAME}?v={ICON_VERSION}")
    font = ('<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>'
            '<link rel="preconnect" href="https://fonts.googleapis.com">'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&display=swap">')
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="naver-site-verification" content="a781e4e18e2ee1be56207b329c29144f582105be" />
<meta name="theme-color" content="#1D4ED8">
<link rel="manifest" href="/manifest.webmanifest?v={ICON_VERSION}">
<link rel="icon" href="/favicon.ico?v={ICON_VERSION}" sizes="any">
<link rel="icon" type="image/svg+xml" href="/icon.svg?v={ICON_VERSION}">
<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png?v={ICON_VERSION}">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png?v={ICON_VERSION}">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png?v={ICON_VERSION}">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v={ICON_VERSION}">
<title>{E(title)}</title><meta name="description" content="{E(desc)}"><meta name="robots" content="{robots}">
{can}{ogurl}<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{BRAND_NAME}">
<meta property="og:image" content="{ogimg}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:type" content="image/png"><meta property="og:image:alt" content="{E(OG_IMAGE_ALT)}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{E(title)}"><meta name="twitter:description" content="{E(desc)}"><meta name="twitter:image" content="{ogimg}"><meta name="twitter:image:alt" content="{E(OG_IMAGE_ALT)}">
{font}{ads}{json_ld}<link rel="stylesheet" href="/css/site.css?v={CSS_VERSION}">{REDESIGN_LINKS}{POLISH_LINKS}<script src="/js/search.js?v={JS_VERSION}"></script><script src="/js/app.js?v={JS_VERSION}"></script><script src="/js/instant.js?v={JS_VERSION}"></script><script src="/js/picker.js?v={JS_VERSION}"></script>{SCROLL_TOP_RESTORE}<script>document.documentElement.classList.add('js')</script><style>html.js .no-js-only{{display:none!important}}</style><noscript><style>#skeleton{{display:none!important}}</style></noscript></head><body>"""


def top_html(crumbs: list[tuple[str, str]], active: str = "academy", loc_region: str = "", today: str = "",
             tab: str = "academy", loc_base: str = "/region/", loc_text: str = "좋은학원 보기") -> str:
    parts = " &gt; ".join(
        f'<a href="{E(u)}">{E(t)}</a>' if u else f'<span aria-current="page">{E(t)}</span>' for t, u in crumbs)
    lr = f' data-loc-region="{E(loc_region)}"' if loc_region else ""
    lb = f' data-loc-base="{E(loc_base)}" data-loc-text="{E(loc_text)}"'
    badge = f'<span class="std-badge num">기준일 {E(today)}</span>' if today else ""
    return (f'<a class="skip" href="#main">본문 바로가기</a><header class="top"><div class="top-in">{BRAND}'
            f'<div class="top-right">{XL.nav_html("academy", "right")}{TOP_PILLS}<a class="top-link" href="/about.html">데이터 안내</a>{badge}</div></div>'
            f'<div class="top-search">{SEARCH_BOX}<div class="locbar" data-locbar{lr}{lb}></div></div></header>'
            f'{ptabs_html(tab)}'
            f'<div class="wrap" id="main"><nav class="crumb">{parts}</nav>')


def mnav_html(active: str = "academy") -> str:
    """모바일 하단 고정 6탭 — 상단 6개 캠퍼스 메뉴와 같은 순서:
    학교·급식·학사 · 학원·교습비 · 돌봄·아동센터 · 안전·놀이터 · 도서관·열람실 · 유치원."""
    lis = []
    for key, href, icon, label, short in TABS:
        if not short:
            continue
        on = ' class="on" aria-current="page"' if key == active else ""
        lis.append(f'<a href="{href}"{on}><span class="mni" aria-hidden="true">{icon}</span><span>{E(short)}</span></a>')
    return '<nav class="mnav" aria-label="6탭 이동(모바일)">' + "".join(lis) + '</nav>'


def footer_html(today: str, active: str = "academy") -> str:
    return (XL.related_html("academy") +
            f'<footer><span>출처: 교육부 나이스(NEIS) · 유치원알리미 · 공공데이터포털 표준데이터 · 기준일 <b class="num">{E(today)}</b></span>'
            '<span class="ft-links"><a href="/about.html">데이터 안내</a><a href="/privacy.html">개인정보처리방침</a>'
            f'<a href="mailto:{E(CONTACT_EMAIL)}">정정·문의 {E(CONTACT_EMAIL)}</a><a href="mailto:{E(CONTACT_EMAIL)}">광고·제휴 문의 {E(CONTACT_EMAIL)}</a></span>'
            f'<div class="ft-brand"><span class="ft-by">{BRAND_NAME} · 우리동네+ 생활포털</span></div>'
            + XL.footer_html("academy") +
            '</footer>'
            + mnav_html(active) + '</div></body></html>')


def page_shell(title: str, desc: str, canonical: str, body_html: str, extra_css: str = "", json_ld: dict | None = None) -> str:
    ld = f'<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>' if json_ld else ""
    return head_html(title, desc, canonical, ld) + f"<style>{extra_css}</style>" + body_html if extra_css else head_html(title, desc, canonical, ld) + body_html


# ---------------------------------------------------------------------------
# 지역 페이지 JS
# ---------------------------------------------------------------------------
REGION_JS = r"""
(function () {
  var CFG = window.__REGION__ || {};
  var I = { id: 0, name: 1, cat: 2, type: 3, course: 4, dong: 5, addr: 6, phone: 7, cap: 8, tmin: 9, tmax: 10, t: 11, tsrc: 12, status: 13, realm: 14, flags: 15, med: 16 };
  var CAT_CLASS = { "예체능": "cat-art", "입시·보습": "cat-study", "외국어·국제화": "cat-lang", "영어·수학": "cat-math", "직업·자격": "cat-job", "코딩·컴퓨터": "cat-it", "기타": "cat-etc" };
  var BRAND_TITLE = document.title.split(" | ")[1] || "우리동네좋은학원";
  var ITEMS = [], view = [], shown = 0, PAGE = 40, currentIt = null;
  var state = { q: "", cat: "ALL", dong: "", smart: {}, noReading: false, sort: "price_asc", feeOnly: false, age: "all", priceMode: "month" };
  var $ = function (sel) { return document.querySelector(sel); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["region"] || "";
  var listEl = $("#list"), moreEl = $("#more"), emptyEl = $("#empty"), skeletonEl = $("#skeleton");
  var countEl = $("#resultCount"), searchEl = $("#q"), sortEl = $("#sort"), feeEl = $("#feeOnly");
  var resetEl = $("#resetBtn"), afEl = $("#activeFilters");

  function won(v) { return Number(v || 0).toLocaleString("ko-KR") + "원"; }
  function priceText(it) { var a = it[I.tmin], b = it[I.tmax]; if (!a) return ""; return a === b ? won(a) : won(a) + " ~ " + won(b); }
  function catClass(c) { return CAT_CLASS[c] || "cat-etc"; }
  function snap(it) {
    return { id: it[I.id], name: it[I.name], cat: it[I.cat], type: it[I.type], course: it[I.course], dong: it[I.dong], addr: it[I.addr], phone: it[I.phone],
      cap: it[I.cap], tmin: it[I.tmin], tmax: it[I.tmax], t: it[I.t], tsrc: it[I.tsrc], status: it[I.status], realm: it[I.realm], med: it[I.med], slug: CFG.slug, label: CFG.label };
  }
  function flagsOf(it) { return it[I.flags] ? String(it[I.flags]).split(",") : []; }
  function prep(it) {
    it._hay = (it[I.name] + " " + it[I.course] + " " + it[I.dong] + " " + it[I.addr] + " " + it[I.cat] + " " + it[I.realm] + " " + (it[I.t] || []).map(function (p) { return p[0]; }).join(" ")).toLowerCase();
  }
  function match(it) {
    if (state.cat !== "ALL" && it[I.cat] !== state.cat) return false;
    if (state.feeOnly && !it[I.tmin]) return false;
    if (state.dong && (it[I.dong] || "") !== state.dong) return false;
    if (state.noReading && flagsOf(it).indexOf("rd") >= 0) return false;
    if (state.age && state.age !== "all") {
      var agf = flagsOf(it), okAge = false;
      if (state.age === "infant") okAge = agf.indexOf("infant") >= 0;
      else if (state.age === "elem") okAge = agf.indexOf("elem") >= 0;
      else if (state.age === "midhigh") okAge = agf.indexOf("midhigh") >= 0;
      else if (state.age === "arts") okAge = agf.indexOf("art") >= 0 || agf.indexOf("engmath") >= 0 || agf.indexOf("lang") >= 0;
      if (!okAge) return false;
    }
    var fl = null;
    for (var k in state.smart) {
      if (!state.smart[k]) continue;
      if (!fl) fl = flagsOf(it);
      if (fl.indexOf(k) < 0) return false;
    }
    if (state.q) {
      var kws = state.q.toLowerCase().split(/\s+/).filter(Boolean);
      for (var i = 0; i < kws.length; i++) { if (it._hay.indexOf(kws[i]) === -1) return false; }
    }
    return true;
  }
  function sortList(arr) {
    var s = state.sort;
    var qToks = state.q ? state.q.toLowerCase().split(/\s+/).filter(Boolean) : [];
    function dongScore(it) {
      var d = (it[I.dong] || "").toLowerCase();
      if (!d) return 1;
      for (var i = 0; i < qToks.length; i++) { if (d === qToks[i] || d.indexOf(qToks[i]) >= 0 || qToks[i].indexOf(d) >= 0) return 0; }
      return 1;
    }
    return arr.sort(function (x, y) {
      if (qToks.length) { var dx = dongScore(x), dy = dongScore(y); if (dx !== dy) return dx - dy; }
      if (s === "price_asc" || s === "price_desc") {
        var a = x[I.tmin] || 0, b = y[I.tmin] || 0;
        if (!a && !b) return x[I.name].localeCompare(y[I.name], "ko");
        if (!a) return 1;
        if (!b) return -1;
        if (a !== b) return s === "price_asc" ? a - b : b - a;
        return x[I.name].localeCompare(y[I.name], "ko");
      }
      if (s === "name") return x[I.name].localeCompare(y[I.name], "ko");
      if (s === "cap") { var c = (y[I.cap] || 0) - (x[I.cap] || 0); return c || x[I.name].localeCompare(y[I.name], "ko"); }
      return 0;
    });
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = text; return e; }

  /* 과목 인덱스 라벨 · 시간당 단가 환산(참고) */
  function subjectIdx(it) {
    var hay = ((it[I.name] || "") + " " + (it[I.course] || "") + " " + (it[I.t] || []).map(function (p) { return p[0] || ""; }).join(" ")).toLowerCase();
    if (/수학|영수/.test(hay)) return ["math", "수학"];
    if (/영어/.test(hay)) return ["eng", "영어"];
    if (it[I.cat] === "예체능" || /피아노|미술|음악|무용|발레|태권도|바이올린|드럼|성악|댄스|합기도|검도|수영|바둑|체육/.test(hay)) return ["art", "예체능"];
    if (it[I.cat] === "코딩·컴퓨터" || /코딩|컴퓨터|프로그래밍|로봇/.test(hay)) return ["code", "코딩"];
    if (it[I.cat] === "외국어·국제화" || /중국어|일본어|외국어|회화/.test(hay)) return ["lang", "외국어"];
    if (/국어|논술/.test(hay)) return ["kor", "국어"];
    if (/과학/.test(hay)) return ["sci", "과학"];
    if (/독서실|스터디/.test(hay)) return ["study", "독서실"];
    if (it[I.cat] === "입시·보습") return ["study", "입시·보습"];
    return ["etc", it[I.cat] || "기타"];
  }
  function courseHourly(name, fee) {
    var nm = String(name || ""), wk = nm.match(/(?:주|매)\s*(\d+)\s*(?:회|번)/) || nm.match(/(\d+)\s*회\s*\/?\s*주/);
    var mi = nm.match(/(\d+)\s*분/), hr = nm.match(/(\d+(?:\.\d+)?)\s*시간/);
    var week = wk ? parseInt(wk[1] || wk[2], 10) : 0, mins = 0, assumed = false;
    if (mi) mins = parseInt(mi[1], 10);
    else if (hr) {
      var nh = parseFloat(hr[1]);
      if (nh >= 10) return { hourly: fee / nh, assumed: false, package: true };
      mins = nh * 60;
    }
    if (!mins) { mins = 60; assumed = true; }
    if (!week) { week = 2; assumed = true; }
    if (week > 7 || week < 1) { week = 2; assumed = true; }
    if (mins > 600 || mins < 20) { mins = 60; assumed = true; }
    var mh = (mins / 60) * week * 4.345;
    return { hourly: mh > 0 ? fee / mh : 0, assumed: assumed, package: false };
  }
  function hourlyInfo(it) {
    if (flagsOf(it).indexOf("rd") >= 0) return null;
    var t = it[I.t] || [], vals = [], assumedAll = true;
    for (var i = 0; i < t.length; i++) {
      var nm = String((t[i] || [])[0] || ""), fee = Number((t[i] || [])[1] || 0);
      if (!fee || fee < 15000 || fee > 1200000) continue;
      if (/1일|1시간|시간권|일일|독서실|스터디/.test(nm)) continue;
      var r = courseHourly(nm, fee);
      if (!r || !r.hourly) continue;
      vals.push(r.hourly); if (!r.assumed) assumedAll = false;
    }
    if (!vals.length) return null;
    vals.sort(function (a, b) { return a - b; });
    var mid = vals.length % 2 ? vals[(vals.length - 1) / 2] : (vals[vals.length / 2 - 1] + vals[vals.length / 2]) / 2;
    return { lo: vals[0], med: mid, hi: vals[vals.length - 1], n: vals.length, assumed: assumedAll };
  }
  function wonRound(v) { return Number(Math.round(v / 100) * 100).toLocaleString("ko-KR") + "원"; }

  function cardFor(it) {
    var art = document.createElement("article");
    art.className = "ac-card"; art.setAttribute("data-id", it[I.id]);
    var subj = subjectIdx(it);
    var idxTab = el("span", "idx-tab idx-" + subj[0], subj[1]); idxTab.setAttribute("aria-hidden", "true");
    art.appendChild(idxTab);
    var main = document.createElement("button");
    main.type = "button"; main.className = "ac-main"; main.setAttribute("aria-label", it[I.name] + " 상세 보기");
    var top = el("div", "ac-top"), bd = el("div", "ac-badges");
    bd.appendChild(el("span", "badge " + catClass(it[I.cat]), it[I.cat]));
    bd.appendChild(el("span", "badge ghost", it[I.type]));
    top.appendChild(bd);
    var priceEl = el("span", "ac-price" + (it[I.tmin] ? "" : " unknown"));
    if (!it[I.tmin]) priceEl.textContent = "교습비 미공개";
    else if (state.priceMode === "hour") {
      var hi = hourlyInfo(it);
      if (hi) {
        priceEl.appendChild(document.createTextNode("시간당 " + wonRound(hi.med)));
        priceEl.appendChild(el("small", "", "월 " + priceText(it) + " 환산"));
        priceEl.title = "과정명의 주N회·M분(없으면 주2회·60분 가정)으로 월 4.345주 환산한 참고값";
      } else priceEl.textContent = priceText(it);
    } else priceEl.textContent = priceText(it);
    top.appendChild(priceEl);
    main.appendChild(top);
    main.appendChild(el("div", "ac-name", it[I.name]));
    var metaBits = [];
    if (it[I.course]) metaBits.push(it[I.course]);
    if (it[I.dong]) metaBits.push(it[I.dong]);
    if (it[I.cap]) metaBits.push("정원 " + it[I.cap] + "명");
    main.appendChild(el("div", "ac-meta", metaBits.join(" · ") || it[I.addr]));
    if (it[I.addr]) main.appendChild(el("div", "ac-addr", it[I.addr]));
    main.addEventListener("click", function () { openDetail(it); });
    art.appendChild(main);

    var acts = el("div", "ac-acts");
    var favB = el("button", "act-btn fav"); favB.type = "button"; favB.setAttribute("data-fav-toggle", it[I.id]); favB.setAttribute("aria-pressed", "false");
    favB.addEventListener("click", function (e) { e.stopPropagation(); toggleFav(it); });
    var cmpB = el("button", "act-btn cmp"); cmpB.type = "button"; cmpB.setAttribute("data-cmp-toggle", it[I.id]); cmpB.setAttribute("aria-pressed", "false");
    cmpB.addEventListener("click", function (e) { e.stopPropagation(); toggleCmp(it); });
    var goB = el("button", "act-btn go", "상세 →"); goB.type = "button";
    goB.addEventListener("click", function (e) { e.stopPropagation(); openDetail(it); });
    acts.appendChild(favB); acts.appendChild(cmpB); acts.appendChild(goB);
    art.appendChild(acts);
    return art;
  }
  function syncButtons() {
    if (!window.AStore) return;
    document.querySelectorAll("[data-fav-toggle]").forEach(function (b) {
      var on = AStore.isFav(b.getAttribute("data-fav-toggle"));
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
      b.textContent = on ? "★ 찜됨" : "☆ 찜";
    });
    document.querySelectorAll("[data-cmp-toggle]").forEach(function (b) {
      var id = b.getAttribute("data-cmp-toggle"), on = AStore.isCmp(id), full = !on && AStore.cmpList().length >= AStore.MAX_CMP;
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
      b.textContent = on ? "✓ 비교 중" : "⚖️ 비교"; b.disabled = full;
      b.title = full ? "최대 " + AStore.MAX_CMP + "곳까지 비교할 수 있어요" : "";
    });
    if (currentIt) syncDetailButtons();
  }
  function toggleFav(it) { if (!window.AStore) return; AStore.toggleFav(snap(it)); }
  function toggleCmp(it) { if (!window.AStore) return; AStore.toggleCmp(snap(it)); }

  function render(reset) {
    if (reset) { listEl.textContent = ""; shown = 0; }
    var frag = document.createDocumentFragment();
    var end = Math.min(shown + PAGE, view.length);
    for (var i = shown; i < end; i++) frag.appendChild(cardFor(view[i]));
    listEl.appendChild(frag);
    shown = end;
    if (shown < view.length) { moreEl.style.display = "block"; moreEl.textContent = "더 보기 (" + (view.length - shown).toLocaleString("ko-KR") + "곳 남음)"; }
    else moreEl.style.display = "none";
    if (!view.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display = view.length ? "none" : "flex";
    if (reset) syncButtons();
  }
  function anyFilter() {
    if (state.q || state.dong || state.cat !== "ALL" || state.noReading || state.feeOnly || (state.age && state.age !== "all")) return true;
    for (var k in state.smart) if (state.smart[k]) return true;
    return false;
  }
  function chipStates() {
    document.querySelectorAll(".fbtn").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-cat") === state.cat); });
    document.querySelectorAll(".dchip").forEach(function (b) { var on = (b.getAttribute("data-dong") || "") === state.dong; b.classList.toggle("active", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
    document.querySelectorAll(".schip").forEach(function (b) {
      var key = b.getAttribute("data-smart");
      var on = key === "rd" ? state.noReading : !!state.smart[key];
      b.classList.toggle("active", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    document.querySelectorAll(".page-age-tabs .age-tab").forEach(function (b) { var on = b.getAttribute("data-age") === state.age; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
    document.querySelectorAll(".price-mode button").forEach(function (b) { var on = b.getAttribute("data-pm") === state.priceMode; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
    feeEl.checked = state.feeOnly; if (sortEl.value !== state.sort) sortEl.value = state.sort;
    resetEl.hidden = !anyFilter();
  }
  function syncUrl() {
    var p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    if (state.cat !== "ALL") p.set("cat", state.cat);
    if (state.dong) p.set("dong", state.dong);
    if (state.age && state.age !== "all") p.set("age", state.age);
    var sm = Object.keys(state.smart).filter(function (k) { return state.smart[k]; });
    if (sm.length) p.set("smart", sm.join(","));
    if (state.noReading) p.set("noReading", "1");
    if (state.sort !== "price_asc") p.set("sort", state.sort);
    if (state.feeOnly) p.set("feeOnly", "1");
    var qs = p.toString();
    try { history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + (location.hash || "")); } catch (e) { }
  }
  function apply(reset) {
    view = sortList(ITEMS.filter(match));
    if (reset !== false) render(true);
    countEl.textContent = view.length.toLocaleString("ko-KR");
    chipStates();
    if (afEl) afEl.textContent = anyFilter() ? ("전체 " + ITEMS.length.toLocaleString("ko-KR") + "곳 중 " + view.length.toLocaleString("ko-KR") + "곳 표시") : "교습비는 교육청 등록 기준 · 과정·기간에 따라 다를 수 있음";
    syncUrl();
  }
  function loadFromUrl() {
    var p = new URLSearchParams(location.search);
    if (p.get("q")) { state.q = p.get("q"); searchEl.value = state.q; }
    if (p.get("cat")) state.cat = p.get("cat");
    if (p.get("dong")) state.dong = p.get("dong");
    if (p.get("age")) state.age = p.get("age");
    if (p.get("smart")) p.get("smart").split(",").forEach(function (k) { if (k) state.smart[k] = true; });
    if (p.get("noReading") === "1") state.noReading = true;
    if (p.get("sort")) state.sort = p.get("sort");
    if (p.get("feeOnly") === "1") state.feeOnly = true;
  }

  /* 상세 모달 */
  function openDetail(it) {
    currentIt = it;
    var dlg = $("#detail");
    $("#dName").textContent = it[I.name];
    var badges = $("#dBadges"); badges.textContent = "";
    badges.appendChild(el("span", "badge " + catClass(it[I.cat]), it[I.cat]));
    badges.appendChild(el("span", "badge ghost", it[I.type]));
    if (it[I.realm]) badges.appendChild(el("span", "badge ghost", it[I.realm]));
    if (flagsOf(it).indexOf("rd") >= 0 && it[I.realm] !== "독서실") badges.appendChild(el("span", "badge ghost", "독서실"));
    if (it[I.dong]) badges.appendChild(el("span", "badge ghost", it[I.dong]));
    $("#dPrice").textContent = it[I.tmin] ? (priceText(it) + (it[I.tmax] && it[I.tmax] !== it[I.tmin] ? " (과정별)" : "")) : "교습비가 공개되지 않은 학원입니다";

    var hInfo = hourlyInfo(it), dHourly = $("#dHourly");
    if (dHourly) {
      if (hInfo) {
        dHourly.hidden = false; dHourly.textContent = "";
        dHourly.appendChild(document.createTextNode("시간당 환산(참고) 약 "));
        dHourly.appendChild(el("b", "", wonRound(hInfo.med)));
        dHourly.appendChild(document.createTextNode(" — 과정명의 주N회·M분 기준" + (hInfo.assumed ? "(정보가 없으면 주2회·60분 가정)" : "") + "으로 월 교습비를 월 4.345주 나눈 값입니다."));
      } else dHourly.hidden = true;
    }

    var fees = $("#dFees"); fees.textContent = "";
    var tlist = it[I.t] || [];
    if (tlist.length) {
      fees.style.display = "table"; $("#dFeeTitle").style.display = "block";
      var thead = document.createElement("thead"), hr = document.createElement("tr");
      hr.appendChild(el("th", "", "교습과정·반")); hr.appendChild(el("th", "", "등록 교습비")); hr.appendChild(el("th", "", "시간당(환산)"));
      thead.appendChild(hr); fees.appendChild(thead);
      var tb = document.createElement("tbody");
      tlist.forEach(function (p) {
        var tr = document.createElement("tr");
        var nm = String(p[0] || "과정"), fee = Number(p[1] || 0);
        tr.appendChild(el("td", "", nm)); tr.appendChild(el("td", "", won(fee)));
        var r = (fee >= 15000 && fee <= 1200000 && !/1일|1시간|시간권|일일|독서실|스터디/.test(nm)) ? courseHourly(nm, fee) : null;
        tr.appendChild(el("td", "fee-hr", r && r.hourly ? "약 " + wonRound(r.hourly) + (r.assumed ? "*" : "") : "-"));
        tb.appendChild(tr);
      });
      fees.appendChild(tb);
    } else { fees.style.display = "none"; $("#dFeeTitle").style.display = "none"; }

    var rows = [
      ["분류", it[I.cat] + (it[I.realm] ? " · " + it[I.realm] : "")],
      ["교습과정", it[I.course] || "-"],
      ["소재지", it[I.addr] + (it[I.dong] ? " (" + it[I.dong] + ")" : "")],
      ["정원", it[I.cap] ? it[I.cap] + "명" : "-"],
      ["전화번호", it[I.phone] || "미등록"],
      ["등록상태", it[I.status] || "-"],
      ["교습비 출처", it[I.tsrc] || "-"],
      ["학원 지정번호", it[I.id] || "-"]
    ];
    var info = $("#dInfo"); info.textContent = "";
    rows.forEach(function (r) { var tr = document.createElement("tr"); tr.appendChild(el("th", "", r[0])); tr.appendChild(el("td", "", r[1])); info.appendChild(tr); });

    var tel = $("#dTel");
    if (it[I.phone]) { tel.style.display = "inline-flex"; tel.href = "tel:" + String(it[I.phone]).replace(/[^\d+]/g, ""); tel.textContent = "📞 전화 걸기 · " + it[I.phone]; }
    else tel.style.display = "none";
    var q = encodeURIComponent((it[I.name] + " " + (it[I.addr] || "")).trim());
    $("#dMapN").href = "https://map.naver.com/p/search/" + q;
    $("#dMapK").href = "https://map.kakao.com/link/search/" + q;
    $("#dNote").value = window.AStore ? AStore.getNote(it[I.id]) : "";
    syncDetailButtons();
    if (dlg.showModal) { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute("open", "");
    try { history.replaceState(null, "", location.pathname + location.search + "#" + encodeURIComponent(it[I.id])); } catch (e) { }
  }
  function syncDetailButtons() {
    if (!currentIt || !window.AStore) return;
    var id = currentIt[I.id];
    var fav = $("#dFav"), cmp = $("#dCmp");
    var onF = AStore.isFav(id), onC = AStore.isCmp(id), full = !onC && AStore.cmpList().length >= AStore.MAX_CMP;
    if (fav) { fav.classList.toggle("on", onF); fav.textContent = onF ? "★ 찜됨" : "☆ 찜하기"; fav.setAttribute("aria-pressed", onF ? "true" : "false"); }
    if (cmp) { cmp.classList.toggle("on", onC); cmp.textContent = onC ? "✓ 비교 중" : "⚖️ 비교 담기"; cmp.setAttribute("aria-pressed", onC ? "true" : "false"); cmp.disabled = full; }
  }
  function closeDetail() {
    var dlg = $("#detail");
    if (dlg.open) dlg.close();
    try { history.replaceState(null, "", location.pathname + location.search); } catch (e) { }
  }
  function openByHash() {
    var h = decodeURIComponent((location.hash || "").slice(1));
    if (!h) return false;
    for (var i = 0; i < ITEMS.length; i++) if (String(ITEMS[i][I.id]) === h) { openDetail(ITEMS[i]); return true; }
    return false;
  }
  window.AOpenDetailById = function (id) {
    for (var i = 0; i < ITEMS.length; i++) if (String(ITEMS[i][I.id]) === String(id)) { openDetail(ITEMS[i]); return true; }
    return false;
  };

  function wire() {
    searchEl.addEventListener("input", function () { state.q = searchEl.value.trim(); apply(); });
    sortEl.addEventListener("change", function () { state.sort = sortEl.value; apply(); });
    feeEl.addEventListener("change", function () { state.feeOnly = feeEl.checked; apply(); });
    document.querySelectorAll(".fbtn").forEach(function (btn) {
      btn.addEventListener("click", function () { state.cat = btn.getAttribute("data-cat"); apply(); });
    });
    document.querySelectorAll(".dchip").forEach(function (btn) {
      btn.addEventListener("click", function () { state.dong = btn.getAttribute("data-dong") || ""; apply(); });
    });
    document.querySelectorAll(".schip").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-smart");
        if (key === "rd") state.noReading = !state.noReading;
        else state.smart[key] = !state.smart[key];
        apply();
      });
    });
    document.querySelectorAll(".page-age-tabs .age-tab").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var a = btn.getAttribute("data-age");
        state.age = (state.age === a) ? "all" : a;
        apply();
      });
    });
    document.querySelectorAll(".price-mode button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.priceMode = btn.getAttribute("data-pm") || "month";
        try { localStorage.setItem("aa_price_mode", state.priceMode); } catch (e) { }
        apply();
      });
    });
    resetEl.addEventListener("click", function () {
      state.q = ""; state.cat = "ALL"; state.dong = ""; state.smart = {}; state.noReading = false; state.feeOnly = false; state.sort = "price_asc"; state.age = "all";
      searchEl.value = ""; apply();
    });
    moreEl.addEventListener("click", function () { render(false); });
    $("#dClose").addEventListener("click", closeDetail);
    var dlg = $("#detail");
    dlg.addEventListener("click", function (e) { if (e.target === dlg) closeDetail(); });
    dlg.addEventListener("close", function () { currentIt = null; try { history.replaceState(null, "", location.pathname + location.search); } catch (e) { } });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && dlg.open) closeDetail(); });
    window.addEventListener("hashchange", function () { openByHash(); });
    var dFav = $("#dFav"), dCmp = $("#dCmp"), dNote = $("#dNote");
    if (dFav) dFav.addEventListener("click", function () { if (currentIt) toggleFav(currentIt); });
    if (dCmp) dCmp.addEventListener("click", function () { if (currentIt) toggleCmp(currentIt); });
    if (dNote) dNote.addEventListener("input", function () {
      if (!currentIt || !window.AStore) return;
      var v = dNote.value;
      if (AStore.isFav(currentIt[I.id]) || v.trim()) AStore.saveNoteAndFav(snap(currentIt), v);
    });
    var share = $("#dShare");
    if (share) share.addEventListener("click", function () {
      if (!currentIt || !window.AStore) return;
      var url = location.origin + location.pathname + "#" + encodeURIComponent(currentIt[I.id]);
      var isMobile = /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent || "");
      if (isMobile && navigator.share) {
        navigator.share({ title: currentIt[I.name] + " · " + BRAND_TITLE, url: url }).catch(function () { AStore.copy(url, "학원 링크를 복사했어요"); });
      } else {
        AStore.copy(url, "학원 링크를 복사했어요");
      }
    });
    if (window.AStore) {
      AStore.on(function () { syncButtons(); });
    }
  }
  function init() {
    try { if (localStorage.getItem("aa_price_mode") === "hour") state.priceMode = "hour"; } catch (e) { }
    wire();
    var url = "/data/" + encodeURIComponent(CFG.slug) + ".json";
    fetch(url)
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (data) {
        ITEMS = data.items || [];
        ITEMS.forEach(prep);
        if (skeletonEl) skeletonEl.style.display = "none";
        loadFromUrl();
        apply();
        if (!openByHash()) { /* 해시 없음 */ }
      })
      .catch(function (err) {
        if (skeletonEl) skeletonEl.style.display = "none";
        var le = $("#loading");
        le.style.display = "block"; le.innerHTML = "";
        le.appendChild(el("strong", "", "학원 목록을 불러오지 못했습니다."));
        le.appendChild(el("div", "", "잠시 후 다시 시도해 주세요. (" + err.message + ")"));
      });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
"""

# ---------------------------------------------------------------------------
# 홈 페이지 JS
# ---------------------------------------------------------------------------
HOME_JS = r"""
(function () {
  var inp = document.getElementById("q"), dd = document.getElementById("qd");
  var MPS = window.ASearch, G = window.AGeo;
  var act = -1, comp = false, nearEl = document.getElementById("nearHome");
  if (!inp || !dd) return;
  function links() { return [].slice.call(dd.querySelectorAll("a")); }
  function open(t) {
    if (!t) { dd.style.display = "none"; dd.innerHTML = ""; inp.setAttribute("aria-expanded", "false"); return; }
    dd.innerHTML = t; act = -1; dd.style.display = "block"; inp.setAttribute("aria-expanded", "true");
  }
  function startInstant() {
    if (!window.AInstant) return;
    window.AInstant.bind({
      index: "/data/search_index.json", base: "/region/", name: "학원·교습소", label: "좋은학원",
      skip: ["region-head", "kpis", "chartcard", "subjchart", "age-tabs"],
      idMap: { q: "aiq" },
      banner: function (p, row, a, n0) {
        var info = MPS && MPS.regionBySlug ? MPS.regionBySlug(p.slug) : null;
        var sg = p.sigungu;
        var subs = ["수학", "영어", "피아노", "미술", "코딩"].map(function (k) {
          var c = info && MPS.kwCount ? MPS.kwCount(k, info.idx) : 0;
          if (!c) return "";
          return '<a class="nearlink" href="/region/' + p.slug + '.html?q=' + encodeURIComponent(k) + '">' + k + ' <span>' + c.toLocaleString("ko-KR") + '곳</span></a>';
        }).join("");
        var near = a.picks.slice(1).map(function (q) {
          return '<a class="nearlink" href="/region/' + q.slug + '.html">' + q.sigungu + ' <span>' + (q.n || 0).toLocaleString("ko-KR") + '곳</span></a>';
        }).join("");
        var links = subs + near +
          '<a class="nearlink" href="/region/' + p.slug + '.html">' + sg + ' 학원 페이지에서 보기 ↗</a>' +
          '<a class="nearlink goto" href="#regions">다른 시·군·구 선택 ↓</a>';
        return '<div class="nearcard instant-banner"><div class="nearcard-h">📍 내 위치 기준 · <b>' + sg + ' 학원·교습소</b> <span class="nmeta">' + n0.toLocaleString("ko-KR") + '곳 · ' + p.d.toFixed(1) + 'km</span></div><div class="nearlinks">' + links + '</div></div>';
      }
    });
  }
  function uniShow(q) {
    var a = '';
    var p1 = MPS ? MPS.load().then(function () {
      a = MPS.results(q, 20) || '';
      if (a.indexOf('검색 결과가 없습니다') >= 0) a = '';
    }) : Promise.resolve();
    var p2 = window.AHub ? window.AHub.load() : Promise.resolve();
    return Promise.all([p1, p2]).then(function () {
      if (q !== inp.value.trim()) return;
      var b = window.AHub ? window.AHub.results(q, 12) : '';
      if (b) {
        // 학교·유치원·도서관 이름으로 바로 찾았고, 과목 키워드(수학·피아노 등)가 아니면 이름 결과를 먼저 (상세 모달로 바로 연결)
        var an = (MPS && MPS.analyze) ? MPS.analyze(q) : null;
        var nameFirst = b.indexOf('이름으로 찾기') >= 0 && !(an && an.kws && an.kws.length);
        open(nameFirst ? b + (a ? '<div class="syn-sep"></div>' + a : '') : ((a ? a + '<div class="syn-sep"></div>' : '') + b)); return;
      }
      if (a) { open(a); return; }
      open('<div class="empty"><span class="empty-ic" aria-hidden="true">🔍</span><b>검색 결과가 없습니다</b><small>지역·학교·학원·도서관 이름이나 과목을 적어 보세요. 예) 목포 수학, 목포고, 태권도</small></div>' + (MPS ? MPS.suggest() : ''));
    });
  }
  function show() {
    var q = inp.value.trim();
    if (!MPS) { open(""); return; }
    if (!q) { Promise.all([MPS.load(), window.AHub ? window.AHub.load() : Promise.resolve()]).then(function () { if (!inp.value.trim()) { open(MPS.suggest() + (window.AHub ? '<div class="syn-sep"></div>' + window.AHub.suggest() : '')); } }); return; }
    uniShow(q);
  }
  function mark(delta) {
    var ls = links(); if (!ls.length) { act = -1; return; }
    act = delta === "reset" ? -1 : (act + delta + ls.length) % ls.length;
    ls.forEach(function (a, k) { a.classList.toggle("act", k === act); });
    try { if (act >= 0) ls[act].scrollIntoView({ block: "nearest" }); } catch (e) { }
  }
  inp.addEventListener("focus", function () { if (MPS) MPS.load().then(function () { if (window.AHub) window.AHub.load(); if (!inp.value.trim()) show(); else if (dd.style.display !== "block") show(); }); });
  inp.addEventListener("compositionstart", function () { comp = true; });
  inp.addEventListener("compositionend", function () { comp = false; show(); });
  inp.addEventListener("input", function (e) { if (comp || e.isComposing) return; show(); });
  inp.addEventListener("search", show);
  inp.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); mark(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); mark(-1); }
    else if (e.key === "Enter") { var ls = links(), a = act >= 0 ? ls[act] : ls[0]; if (a) { e.preventDefault(); location.href = a.getAttribute("href"); } }
    else if (e.key === "Escape") { e.preventDefault(); open(""); }
  });
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-q]")) return; if (!inp.contains(e.target) && !dd.contains(e.target)) open(""); });
  window.addEventListener("ageo", function () { if (dd.style.display === "block") show(); });
  document.querySelectorAll("[data-q]").forEach(function (b) {
    b.addEventListener("click", function (e) {
      e.preventDefault(); inp.value = b.getAttribute("data-q");
      try { inp.scrollIntoView({ block: "center", behavior: "smooth" }); } catch (x) { }
      inp.focus(); show();
    });
  });
  /* 지역 목록 빠른 필터 */
  var rq = document.getElementById("rq"), rcount = document.getElementById("rcount");
  if (rq) {
    var blocks = [].slice.call(document.querySelectorAll(".sido-block"));
    var chips = [].slice.call(document.querySelectorAll(".sido-block .region-chip"));
    var runFilter = function () {
      var v = rq.value.trim().toLowerCase(), kws = v.split(/\s+/).filter(Boolean), shown = 0;
      chips.forEach(function (c) {
        var hay = (c.getAttribute("data-name") || "").toLowerCase();
        var ok = kws.every(function (k) { return hay.indexOf(k) !== -1; });
        c.classList.toggle("hide", !ok); if (ok) shown++;
      });
      blocks.forEach(function (b) { b.classList.toggle("hide", !b.querySelector(".region-chip:not(.hide)")); });
      if (rcount) rcount.textContent = v ? ("'" + rq.value.trim() + "' 지역 " + shown + "곳") : (chips.length + "개 지역");
    };
    rq.addEventListener("input", runFilter);
    runFilter();
  }
  /* ?q= 로 들어오면 검색어를 채우고 결과를 바로 연다 */
  var pq = new URLSearchParams(location.search).get("q");
  if (pq) {
    inp.value = pq;
    MPS && MPS.load().then(function () { show(); });
  }
  if (MPS && MPS.load) MPS.load().then(startInstant); else startInstant();
})();
"""

# 모눈 공책 교습비 비교 피드 — 지역·동네·연령대 탭을 누르면 과목별 막대를 다시 그린다
FEED_JS = r"""
(function () {
  var SECTION = document.getElementById("tuitionFeed"); if (!SECTION) return;
  var barsEl = document.getElementById("feedBars"), metaEl = document.getElementById("feedMeta"),
      rtabsEl = SECTION.querySelector(".rtabs"), dtabsEl = SECTION.querySelector(".dtabs"),
      goEl = document.getElementById("feedGo"), ageEl = SECTION.querySelector(".feed-age-tabs");
  var FD = null, loading = null, state = { ri: 0, age: "all", dong: "전체" };
  var SUBJ_QRY = { math: "?q=수학", eng: "?q=영어", kor: "?q=국어", sci: "?q=과학", art: "?cat=예체능", code: "?q=코딩", lang: "?cat=외국어·국제화" };
  function won(v) { return Number(v || 0).toLocaleString("ko-KR") + "원"; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function load() {
    if (FD) return Promise.resolve(FD);
    if (loading) return loading;
    loading = fetch("/data/tuition_feed.json").then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) { FD = d; return d; }).catch(function () { loading = null; return null; });
    return loading;
  }
  function barRow(reg, key, label, tri, nat) {
    var n = tri[0], med = tri[1], base = (nat && nat[2]) || med || 1;
    var mx = Math.max(med, base) * 1.18, pct = Math.max(6, Math.min(100, med / mx * 100)), bpct = Math.min(98, base / mx * 100);
    var delta = base ? (med - base) / base * 100 : 0, above = delta > 1;
    var dtxt = "전국 평균 " + won(Math.round(base)) + " 대비 " + (delta >= 0 ? "+" : "") + delta.toFixed(0) + "%";
    var dcls = above ? "up" : (delta < -1 ? "down" : "");
    return '<a class="sb-row" href="/region/' + encodeURIComponent(reg.slug) + '.html' + (SUBJ_QRY[key] || "") + '" data-subj="' + key + '">' +
      '<span class="idx-tab idx-' + key + '">' + esc(label) + '</span>' +
      '<span class="sb-track" aria-hidden="true"><i class="' + (above ? "above" : "") + '" style="width:' + pct.toFixed(1) + '%"></i><em style="left:' + bpct.toFixed(1) + '%"></em></span>' +
      '<span class="sb-val num">' + won(med) + '<small class="' + dcls + '">' + dtxt + '</small><small class="sb-n">' + n.toLocaleString("ko-KR") + '개 과정</small></span></a>';
  }
  function renderBars() {
    var reg = FD.regions[state.ri]; var map = (reg.stats[state.age] || {})[state.dong] || {};
    var nat = FD.national[state.age] || {}; var out = "";
    FD.subjects.forEach(function (sp) { var tri = map[sp[0]]; if (!tri) return; out += barRow(reg, sp[0], sp[1], tri, nat[sp[0]]); });
    barsEl.innerHTML = out || '<p class="sb-empty">이 연령대·동네에 공개된 교습비 과정이 아직 없습니다. 다른 연령대나 동네 탭을 눌러 보세요.</p>';
    Array.prototype.forEach.call(dtabsEl.querySelectorAll(".dtab"), function (b) { var on = b.getAttribute("data-dong") === state.dong; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); });
    Array.prototype.forEach.call(rtabsEl.querySelectorAll(".rtab"), function (b) { var on = Number(b.getAttribute("data-ri")) === state.ri; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); });
    Array.prototype.forEach.call(ageEl.querySelectorAll(".age-tab"), function (b) { var on = b.getAttribute("data-age") === state.age; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
    var agLabel = "";
    FD.ages.forEach(function (a) { if (a[0] === state.age) agLabel = a[1]; });
    metaEl.innerHTML = '<span><b>' + esc(reg.label) + '</b> 학원·교습소 <b class="num">' + reg.n.toLocaleString("ko-KR") + '</b>곳</span>' +
      '<span>교습비 공개 <b class="num">' + reg.wt.toLocaleString("ko-KR") + '</b>곳 · 중위 <b class="num">' + won(reg.med) + '</b></span>' +
      (state.dong !== "전체" ? '<span class="fm-tag">' + esc(state.dong) + '</span>' : '') +
      (state.age !== "all" ? '<span class="fm-tag up">' + esc(agLabel) + '</span>' : '');
    if (goEl) { goEl.href = "/region/" + encodeURIComponent(reg.slug) + ".html"; goEl.textContent = reg.label + " 학원 페이지에서 보기 →"; }
  }
  function bindDongs() {
    Array.prototype.forEach.call(dtabsEl.querySelectorAll(".dtab"), function (b) {
      b.addEventListener("click", function () { state.dong = b.getAttribute("data-dong"); renderBars(); });
    });
  }
  function renderDongs() {
    var reg = FD.regions[state.ri];
    var h = '<button type="button" class="dtab' + (state.dong === "전체" ? " on" : "") + '" role="tab" aria-selected="' + (state.dong === "전체") + '" data-dong="전체">전체</button>';
    reg.dongs.forEach(function (d) {
      h += '<button type="button" class="dtab' + (state.dong === d[0] ? " on" : "") + '" role="tab" aria-selected="' + (state.dong === d[0]) + '" data-dong="' + esc(d[0]) + '">' + esc(d[0]) + ' <small>' + Number(d[1]).toLocaleString("ko-KR") + '</small></button>';
    });
    dtabsEl.innerHTML = h; bindDongs();
  }
  function ensure(cb) {
    load().then(function (d) {
      if (!d) { barsEl.innerHTML = '<p class="sb-empty">교습비 비교 데이터를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</p>'; return; }
      cb();
    });
  }
  Array.prototype.forEach.call(rtabsEl.querySelectorAll(".rtab"), function (b) {
    b.addEventListener("click", function () { ensure(function () { state.ri = Number(b.getAttribute("data-ri")); state.dong = "전체"; renderDongs(); renderBars(); }); });
  });
  Array.prototype.forEach.call(ageEl.querySelectorAll(".age-tab"), function (b) {
    b.addEventListener("click", function () {
      ensure(function () {
        var a = b.getAttribute("data-age"); state.age = (state.age === a) ? "all" : a; renderBars();
        if (window.innerWidth <= 760) { var y = SECTION.querySelector(".feed-panel"); if (y && y.getBoundingClientRect().top < 0) { try { y.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { } } }
      });
    });
  });
  bindDongs();
  if (window.requestIdleCallback) requestIdleCallback(function () { load(); }, { timeout: 3500 }); else setTimeout(load, 2500);
})();
"""



def skeleton_cards(n: int = 6) -> str:
    card = ('<div class="skcard" aria-hidden="true"><span class="skl w30"></span><span class="skl thick w75"></span>'
            '<span class="skl w60"></span><span class="skl w90"></span></div>')
    return card * n


def build_region_page(key, arr, st, coords, regions, region_stats, ordered_regions, today, items_meta, national=None) -> str:
    sido, sigungu = key
    slug = st["slug"]
    label = st["label"]
    cats = st["cats"]
    types = st["types"]
    c = coords[slug]

    def pack(a: dict) -> list:
        tsrc = a.get("tsrc", "")
        if tsrc == "NEIS":
            tsrc = "나이스(NEIS) 실시간"
        return [
            a["id"], a["name"], a["cat"], a["type"], a.get("course", ""), a.get("dong", ""),
            a.get("addr", ""), a.get("phone", ""), a.get("cap", 0) or 0, a.get("tmin", 0) or 0, a.get("tmax", 0) or 0,
            a.get("t", []) or [], tsrc, a.get("status", ""), a.get("realm", ""),
            ",".join(a["_flags"]), a.get("_med", 0),
        ]

    arr_sorted = sorted(arr, key=lambda a: (0 if a.get("tmin") else 1, a.get("tmin") or 0, a["name"]))
    # 2026-12-31 SEO — 지역 페이지 정적 시설 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
    ssr_items = []
    for a in arr_sorted:
        tmin, tmax = a.get("tmin") or 0, a.get("tmax") or 0
        if tmin:
            pay = f"교습비 {tmin:,}원" + (f"~{tmax:,}원" if tmax and tmax != tmin else "")
        else:
            pay = "교습비 미공개"
        meta = " · ".join(x for x in [a.get("cat") or "", a.get("type") or "", pay, a.get("dong") or ""] if x)
        ssr_items.append((a["name"], a["id"], meta))
    ssr_block, empty_html = ssr_region_block("region", slug, sigungu, "학원·교습소", ssr_items,
                                             "조건에 맞는 학원이 없습니다.", "검색어나 필터를 바꿔 보세요.")
    payload = {
        "slug": slug, "label": label, "sido": sido, "sigungu": sigungu,
        "count": st["count"], "withTuition": st["with_tuition"], "updated": today,
        "items": [pack(a) for a in arr_sorted],
    }
    (DATA_DIR / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # 분류 버튼
    cat_btns = [f'<button type="button" class="fbtn active" data-cat="ALL">전체 <small>{st["count"]:,}</small></button>']
    for cat, n in cats:
        cat_btns.append(f'<button type="button" class="fbtn" data-cat="{E(cat)}">{E(cat)} <small>{n:,}</small></button>')

    # 동네 칩
    dong_btns = ['<button type="button" class="dchip active" data-dong="" aria-pressed="true">전체 동네</button>']
    for dname, dn in st["dongs"]:
        dong_btns.append(f'<button type="button" class="dchip" data-dong="{E(dname)}" aria-pressed="false">{E(dname)} <small>{dn:,}</small></button>')

    # 분야별 시세 차트
    chart = st["chart"]
    max_med = max((x["med"] for x in chart), default=0) or 1
    chart_rows = []
    for x in chart:
        pct = (x["med"] / max_med * 100) if x["med"] else 0
        chart_rows.append(
            f'<div class="chart-row"><div class="chart-lab"><span class="badge {CAT_CLASS.get(x["cat"], "cat-etc")}">{E(x["cat"])}</span>'
            f'<small>{x["n"]:,}곳</small></div>'
            f'<div class="chart-bar" aria-hidden="true"><i style="width:{max(pct, 2):.1f}%"></i></div>'
            f'<div class="chart-val num">{fmt_won(x["med"]) if x["med"] else "-"}<small>중위</small></div></div>')
    chart_html = ""
    if chart_rows:
        chart_html = (f'<section class="card chartcard" aria-label="분야별 교습비 시세">'
                      f'<div class="chart-head"><h2>분야별 교습비 시세</h2><span class="sub">분류별 학원 수 · 교습비 중위값(최저 기준) · 독서실 일일권 제외</span></div>'
                      f'{"".join(chart_rows)}'
                      f'<p class="chart-note">* 학원별 공개 교습비의 최저 금액을 기준으로 분류별 중위값을 계산했습니다. 독서실 일일권·시간권(예: 4,000원)이 섞이면 시세가 왜곡되어 독서실은 중위값에서 뺐습니다.</p></section>')

    # 모눈 공책: 과목별 전국 평균 대비 교습비 막대 그래프
    subj_map = st.get("subjects") or {}
    srows = []
    for k, label in [(k, l) for k, l, _w in SUBJECTS]:
        tri = subj_map.get(k)
        if not tri:
            continue
        srows.append(_feed_bar_html(k, label, tri, (national or {}).get(k), SUBJ_QRY.get(k, "?")))
    subj_chart = ""
    if srows:
        subj_chart = (f'<section class="card subjchart" aria-label="과목별 평균 대비 교습비">'
                      f'<div class="chart-head"><h2><span class="subjchart-title">과목별 평균 대비 교습비</span><span class="subjchart-tag">세로선 = 전국 평균</span></h2>'
                      f'<span class="sub">{E(sigungu)} · 과목별 등록 교습비 중위값 · 막대가 길수록 비쌉니다</span></div>'
                      f'<div class="subj-bars">{"".join(srows)}</div>'
                      f'<p class="chart-note sc-note">* 학원이 교육청에 등록한 과정별 교습비(월 1.5만~120만 원)를 과목으로 묶어 중위값을 냈습니다. 독서실 일일권·시간권은 뺐습니다. 과목을 누르면 해당 학원만 걸러 보여 드립니다.</p></section>')

    rate = st["with_tuition"] / st["count"] * 100 if st["count"] else 0
    kpis = (
        '<div class="kpis">'
        f'<div class="kpi"><div class="num">{st["count"]:,}</div><div class="lbl">등록 학원·교습소</div></div>'
        f'<div class="kpi"><div class="num">{st["with_tuition"]:,}</div><div class="lbl">교습비 공개 ({rate:.0f}%)</div></div>'
        f'<div class="kpi"><div class="num">{fmt_won(st["median_tmin"]) if st["median_tmin"] else "-"}</div><div class="lbl">교습비 중위값(최저 기준)</div></div>'
        f'<div class="kpi"><div class="num">{types.get("학원", 0):,} · {types.get("교습소", 0):,}</div><div class="lbl">학원 · 교습소</div></div>'
        '</div>')

    # 가까운 시·군·구 (좌표 기준) + 같은 시·도 다른 지역
    near_list = []
    for ((s2, sg2), arr2) in ordered_regions:
        if (s2, sg2) == key:
            continue
        st2 = region_stats[(s2, sg2)]
        cc = coords[st2["slug"]]
        dkm = haversine(c["lat"], c["lng"], cc["lat"], cc["lng"])
        near_list.append((dkm, s2, sg2, st2))
    near_list.sort(key=lambda x: x[0])
    near_html = ""
    if near_list:
        near_html = '<div class="sub-h">📍 가까운 시·군·구</div><div class="region-grid">' + "".join(
            f'<a href="/region/{st2["slug"]}.html">{E(sg2)} <small>{st2["count"]:,}곳 · {dkm:.1f}km</small></a>'
            for dkm, s2, sg2, st2 in near_list[:5]) + '</div>'
    siblings = sorted(
        [((s, sg), region_stats[(s, sg)]) for (s, sg) in regions if s == sido and sg != sigungu],
        key=lambda x: (-x[1]["count"], x[0][1]),
    )[:12]
    sib_html = ""
    if siblings:
        sib_html = f'<div class="sub-h">{E(sido)} 다른 지역 학원 보기</div><div class="region-grid">' + "".join(
            f'<a href="/region/{rst["slug"]}.html">{E(sg)} <small>{rst["count"]:,}곳</small></a>' for (_, sg), rst in siblings) + '</div>'
    related = f'<section class="related card">{near_html}{sib_html}</section>' if (near_html or sib_html) else ""

    summary_text = (
        f"{E(sido)} {E(sigungu)}에는 교육청에 등록된 학원·교습소가 {st['count']:,}곳 있고, "
        f"이 중 {st['with_tuition']:,}곳의 교습비가 공개되어 있습니다. "
        + (f"교습비(최저 기준) 중위값은 {fmt_won(st['median_tmin'])}이며, 과정별 교습비 범위는 {fmt_won(st['min_tmin'])}부터 {fmt_won(st['max_tmax'])}까지입니다. "
           if st["median_tmin"] else "")
        + "분야별 시세를 비교하고, 학원을 최대 4곳까지 나란히 비교하거나 ★ 찜·상담 메모를 남겨 보세요."
    )
    h1 = f"{sigungu} 학원·교습소 교습비 비교"
    title = f"{h1} ({st['count']:,}곳) | {BRAND_NAME}"
    desc = f"{sido} {sigungu} 학원·교습소 {st['count']:,}곳의 교육청 등록 교습비·교습과정·주소를 검색하고 비교하세요. 분야별 교습비 시세와 동네별 필터, 학원 나란히 비교 기능을 제공합니다."

    cfg = json.dumps({"slug": slug, "label": label, "sido": sido, "sigungu": sigungu, "n": st["count"]}, ensure_ascii=False)
    crumbs = [("홈", "/"), (sido, f"/?sido={slugify(sido)}#regions"), (sigungu, "")]

    body = (
        top_html(crumbs, active="academy", loc_region=slug, today=today, tab="academy")
        + age_tabs_html("page-age-tabs")
        + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">{len(cats)}개 분류 · {len(st['dongs'])}개 동네</span></h1>
  <p class="summary">{summary_text}</p>
</header>
{kpis}
{ad_slot("Google AdSense 광고 영역 (상단)")}
<section class="controls card" aria-label="검색과 필터">
  <div class="csearch"><span class="bs-ic">{SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="학원명·과목·동네 검색 (예: 수학, 영어, 옥암동)" autocomplete="off" aria-label="학원명·과목·동네 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <label class="sr-only" for="sort">정렬</label>
    <select id="sort" aria-label="정렬">
      <option value="price_asc">교습비 낮은순</option>
      <option value="price_desc">교습비 높은순</option>
      <option value="name">이름순</option>
      <option value="cap">정원 많은순</option>
    </select>
    <label class="toggle"><input type="checkbox" id="feeOnly"> 교습비 공개만</label>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="학년·목적 스마트 필터">
    <span class="chip-l">스마트 필터</span>
    <button type="button" class="schip" data-smart="elem" aria-pressed="false">유아·초등</button>
    <button type="button" class="schip" data-smart="midhigh" aria-pressed="false">중·고등</button>
    <button type="button" class="schip" data-smart="engmath" aria-pressed="false">영어·수학</button>
    <button type="button" class="schip" data-smart="art" aria-pressed="false">예체능</button>
    <button type="button" class="schip" data-smart="it" aria-pressed="false">코딩</button>
    <button type="button" class="schip" data-smart="rd" aria-pressed="false">독서실 제외</button>
  </div>
  <div class="chiprow dongrow" role="group" aria-label="동네 필터">
    <span class="chip-l">동네</span>
    {''.join(dong_btns)}
  </div>
  <div class="chiprow" role="group" aria-label="분류 필터">
    <span class="chip-l">분류</span>
    {''.join(cat_btns)}
  </div>
</section>
<div class="result-bar"><span>검색 결과 <strong id="resultCount">{st['count']:,}</strong>곳</span>
  <div class="price-mode" role="group" aria-label="교습비 표시 방법"><span class="pm-lb">교습비</span>
    <button type="button" data-pm="month" class="on" aria-pressed="true">월 총액</button>
    <button type="button" data-pm="hour" aria-pressed="false">시간당 단가</button></div>
  <span class="note" id="activeFilters">교습비는 교육청 등록 기준 · 과정·기간에 따라 다를 수 있음</span></div>
<div class="loading" id="loading" style="display:none"></div>
<div class="list" id="skeleton" aria-hidden="true">{skeleton_cards(6)}</div>
{ssr_block}
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
{subj_chart}
{chart_html}
{ad_slot("Google AdSense 광고 영역 (하단)")}
<section class="card" aria-label="학원 상담 전 체크리스트">
  <h2 style="margin-top:0">학원 상담 전 체크리스트 5가지</h2>
  <details class="checklist"><summary>상담 전에 꼭 물어볼 5가지 <span>펼쳐 보기</span></summary>
    <ol>
      <li><b>기타경비 6종은 따로 내나요?</b> 모의고사비·재료비·피복비·급식비·기숙사비·차량비가 교습비와 분리되어 있는지 확인하세요.</li>
      <li><b>실제 반 인원은 몇 명인가요?</b> 교육청 등록 정원과 실제 반 정원이 다를 수 있어요.</li>
      <li><b>결석 시 보강 규정은?</b> 보강 가능 횟수·기한·다른 반 수강 가능 여부를 물어보세요.</li>
      <li><b>셔틀버스가 있나요? 노선은 어디까지인가요?</b> 운행 시간과 추가 요금 여부도 확인하세요.</li>
      <li><b>최근 교습비가 바뀐 적 있나요?</b> 등록 교습비와 실제 수강료가 다르지 않은지, 인상 예정이 있는지 확인하세요.</li>
    </ol>
  </details>
</section>
{related}
<p class="note" style="margin-top:22px;">* 본 페이지의 교습비는 교육청에 등록·신고된 과정별 금액입니다. 교재비·모의고사비·차량비 등은 별도일 수 있고, 실제 반별 수강료는 학원에 직접 확인해 주세요. 독서실 일일권·시간권이나 직업과정 총액이 포함되어 보일 수 있으니 과정명과 단위를 꼭 확인하세요. 폐원·개명 등으로 실제와 다른 정보가 있을 수 있습니다.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-price" id="dPrice"></div>
    <div class="dlg-hourly" id="dHourly" hidden></div>
    <div class="dlg-tools">
      <button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button>
      <button type="button" class="act-btn cmp" id="dCmp" aria-pressed="false">⚖️ 비교 담기</button>
    </div>
    <label class="dlg-memo-l" for="dNote">상담 메모 (찜한 학원에 함께 저장)</label>
    <textarea class="dlg-memo" id="dNote" rows="2" placeholder="예: 레벨테스트 12/27 오후 4시 · 셔틀 노선 확인"></textarea>
    <div class="dlg-section-t" id="dFeeTitle">과정별 등록 교습비</div>
    <table class="tbl fee" id="dFees"></table>
    <details class="guide"><summary>교습비 해석 안내 <span>일일권·총액·월 환산 확인</span></summary>
      <ul>
        <li>표의 금액은 해당 학원이 교육청에 등록·신고한 <b>과정별 교습비</b>입니다. 과정마다 대상·주당 횟수·기간이 달라 금액이 다릅니다.</li>
        <li><b>독서실·스터디카페</b>는 '1일권(예: 4,000원)', '1시간' 같은 이용권 금액이 섞여 있어 최저가가 실제 월 수강료보다 매우 낮게 보일 수 있습니다. 스마트 필터의 '독서실 제외'를 켜면 독서실을 빼고 볼 수 있어요.</li>
        <li><b>직업과정·자격증 과정</b>은 6개월~1년 전체 기간의 <b>총액</b>으로 등록된 경우가 있습니다. 월 수강료로 착각하지 말고 과정명과 기간을 확인하세요.</li>
        <li>기간 표시가 없는 금액은 보통 <b>월 단위</b> 교습비입니다. '1개월 25만 원'처럼 기간이 붙어 있으면 그 단위를 그대로 읽으면 됩니다.</li>
        <li>교재비·모의고사비·재료비·피복비·급식비·기숙사비·차량비 등 기타경비는 교습비에 포함되지 않을 수 있습니다.</li>
      </ul>
    </details>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn teal" id="dTel" href="#">📞 전화 걸기</a>
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
      <button type="button" class="btn ghost" id="dShare">🔗 링크 공유·복사</button>
    </div>
    <details class="checklist"><summary>학원 상담 전 체크리스트 5가지 <span>펼쳐 보기</span></summary>
      <ol>
        <li><b>기타경비 6종은 따로 내나요?</b> 모의고사비·재료비·피복비·급식비·기숙사비·차량비가 교습비와 분리되어 있는지 확인하세요.</li>
        <li><b>실제 반 인원은 몇 명인가요?</b> 교육청 등록 정원과 실제 반 정원이 다를 수 있어요.</li>
        <li><b>결석 시 보강 규정은?</b> 보강 가능 횟수·기한·다른 반 수강 가능 여부를 물어보세요.</li>
        <li><b>셔틀버스가 있나요? 노선은 어디까지인가요?</b> 운행 시간과 추가 요금 여부도 확인하세요.</li>
        <li><b>최근 교습비가 바뀐 적 있나요?</b> 등록 교습비와 실제 수강료가 다르지 않은지, 인상 예정이 있는지 확인하세요.</li>
      </ol>
    </details>
    <p class="dlg-note">* 교육청 등록 기준입니다. 교재비·모의고사비 등 기타 경비와 실제 반별 수강료는 학원에 직접 확인해 주세요.</p>
  </div>
</dialog>
<script>window.__REGION__ = {cfg};</script>
<script>{REGION_JS}</script>
"""
        + footer_html(today, active="academy")
    )
    json_ld = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": sido, "item": f"{SITE_URL}/?sido={slugify(sido)}#regions"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE_URL}/region/{slug}.html"},
        ],
    }
    return page_shell(title, desc, f"{SITE_URL}/region/{slug}.html", body, json_ld=json_ld)


def main():
    global CSS_VERSION, JS_VERSION
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    for d in (REGION_DIR, DATA_DIR, CSS_DIR, JS_DIR):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    # 정적 자산 복사 + 해시 버전
    for f in PWA_ICON_FILES:
        shutil.copyfile(ASSETS / "icons" / f, DIST_DIR / f)
    shutil.copyfile(ASSETS / "icons" / "icon.svg", DIST_DIR / "icon.svg")
    for f in OG_FILES:
        shutil.copyfile(ASSETS / "og" / f, DIST_DIR / f)
    (DIST_DIR / "brand").mkdir(exist_ok=True)
    shutil.copyfile(ASSETS / "brand" / "jeonnampost-h.png", DIST_DIR / "brand" / "jeonnampost-h.png")
    shutil.copyfile(ASSETS / "brand" / "hero-notebook.svg", DIST_DIR / "brand" / "hero-notebook.svg")

    import sys as _sys
    _sys.modules.setdefault("build_academy_site", _sys.modules[__name__])
    import build_extra as extra
    theme_css = (ROOT / "scripts" / "notebook_theme.css").read_text(encoding="utf-8")
    css_text = SITE_CSS.strip() + "\n" + extra.EXTRA_CSS.strip() + "\n" + theme_css.strip() + "\n" + XL.css() + "\n" + LC.css(accent="var(--forest)", accent_d="var(--forest-d)", soft="var(--forest-soft)", line="var(--forest-line)", ink="var(--ink)", shadow="rgba(30,58,95,.45)", icon_from="var(--amber-l)", icon_to="var(--amber)") + "\n"
    css_text = css_text + "\n" + SSR_CSS.strip() + "\n"
    (CSS_DIR / "site.css").write_text(css_text, encoding="utf-8")
    for _name in REDESIGN_CSS + POLISH_CSS:  # 2026-12-30 리디자인 override·패치 CSS + 2026-12-31 보완 CSS → dist/css/
        shutil.copyfile(ASSETS / _name, CSS_DIR / _name)
    CSS_VERSION = hashlib.sha256(css_text.encode()).hexdigest()[:10]
    search_js = (ROOT / "scripts" / "search.js").read_text(encoding="utf-8")
    app_js = (ROOT / "scripts" / "app.js").read_text(encoding="utf-8") + "\n" + XL.js()
    instant_js = (ROOT / "scripts" / "instant.js").read_text(encoding="utf-8")
    picker_js = (ROOT / "scripts" / "picker.js").read_text(encoding="utf-8")
    (JS_DIR / "search.js").write_text(search_js, encoding="utf-8")
    (JS_DIR / "app.js").write_text(app_js, encoding="utf-8")
    (JS_DIR / "instant.js").write_text(instant_js, encoding="utf-8")
    (JS_DIR / "picker.js").write_text(picker_js, encoding="utf-8")
    JS_VERSION = hashlib.sha256((search_js + app_js + instant_js + picker_js).encode()).hexdigest()[:10]

    items = load_data()
    coords = load_coords()
    regions: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for a in items:
        a["_flags"] = flags_of(a)
        a["_med"] = item_median(a)
        regions[(a["sido"], a["sigungu"])].append(a)

    def sido_key(sido: str):
        return (SIDO_ORDER.index(sido) if sido in SIDO_ORDER else 99, sido)

    region_stats = {}
    for (sido, sigungu), arr in regions.items():
        tmins = [a["tmin"] for a in arr if a.get("tmin")]
        cats = Counter(a["cat"] for a in arr).most_common()
        types = Counter(a["type"] for a in arr)
        dongs = Counter(a["dong"] for a in arr if a.get("dong")).most_common(10)
        region_stats[(sido, sigungu)] = {
            "slug": region_slug(sido, sigungu), "label": f"{sido} {sigungu}", "count": len(arr),
            "with_tuition": len(tmins), "median_tmin": int(statistics.median(tmins)) if tmins else 0,
            "min_tmin": min(tmins) if tmins else 0,
            "max_tmax": max((a["tmax"] for a in arr if a.get("tmax")), default=0),
            "cats": cats, "types": types, "dongs": dongs, "chart": chart_for(arr),
            "subjects": region_subject_stats(arr),
        }

    ordered_regions = sorted(regions.items(), key=lambda kv: (sido_key(kv[0][0]), -len(kv[1]), kv[0][1]))
    reg_idx = {key: i for i, (key, _arr) in enumerate(ordered_regions)}

    # 시·도 통계
    sido_stats = []
    for sido in sorted({k[0] for k in regions}, key=sido_key):
        sub = [((s, sg), region_stats[(s, sg)]) for (s, sg) in regions if s == sido]
        cnt = sum(r["count"] for _, r in sub)
        with_t = sum(r["with_tuition"] for _, r in sub)
        sido_stats.append({"sido": sido, "count": cnt, "with_tuition": with_t, "regions": len(sub)})
    total_count = len(items)
    total_with_tuition = sum(1 for a in items if a.get("tmin"))
    total_regions = len(regions)
    max_sido = max(s["count"] for s in sido_stats)
    today = datetime.now().strftime("%Y-%m-%d")

    # 모눈 공책 교습비 비교 피드 (홈·지역 페이지 과목 차트 공용)
    print("교습비 비교 피드 계산 중 ...")
    tuition_feed = build_tuition_feed(items, region_stats, ordered_regions, today)
    (DATA_DIR / "tuition_feed.json").write_text(
        json.dumps(tuition_feed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    national_subjects = tuition_feed["national"].get("all", {})

    # ---------------- 검색 인덱스 (지역·동네·과목) ----------------
    regions_index = []
    for key, arr in ordered_regions:
        st = region_stats[key]
        c = coords[st["slug"]]
        regions_index.append({
            "slug": st["slug"], "sido": key[0], "sigungu": key[1], "n": st["count"],
            "tuition": st["with_tuition"], "med": st["median_tmin"],
            "lat": c["lat"], "lng": c["lng"], "cats": dict(st["cats"]),
            "dongs": [[d, n] for d, n in st["dongs"]],
        })

    kw_counters = {k: Counter() for k in KEYWORDS}
    dong_map: dict[str, Counter] = defaultdict(Counter)
    for a in items:
        hay = hay_of(a)
        ridx = reg_idx[(a["sido"], a["sigungu"])]
        for k in KEYWORDS:
            if k in hay:
                kw_counters[k][ridx] += 1
        d = (a.get("dong") or "").strip()
        if d:
            dong_map[d][ridx] += 1
    keywords_json = []
    kw_totals = {}
    for k in KEYWORDS:
        cnt = kw_counters[k]
        total = sum(cnt.values())
        if total:
            by = cnt.most_common()
            keywords_json.append({"k": k, "total": total, "by": [[i, c] for i, c in by]})
            kw_totals[k] = total
    dongs_json = {d: [[i, c] for i, c in cnt.most_common(6)] for d, cnt in dong_map.items()}

    search_index = {
        "v": 1, "generated": today, "total": total_count,
        "regions": regions_index, "keywords": keywords_json, "dongs": dongs_json,
    }
    (DATA_DIR / "search_index.json").write_text(json.dumps(search_index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    geo_list = []
    for key, _arr in ordered_regions:
        st = region_stats[key]
        c = coords[st["slug"]]
        geo_list.append({"slug": st["slug"], "sido": key[0], "sigungu": key[1], "lat": c["lat"], "lng": c["lng"], "n": st["count"]})
    (DATA_DIR / "regions_geo.json").write_text(
        json.dumps({"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "count": len(geo_list), "regions": geo_list},
                   ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---------------- 5탭 확장 빌드 (학교·유치원·도서관·체육돌봄) ----------------
    academy_counts = {region_stats[(s, sg)]["slug"]: region_stats[(s, sg)]["count"] for (s, sg) in regions}
    ordered_slugs = [region_stats[key]["slug"] for key, _arr in ordered_regions]
    extra_urls = extra.build_all(coords, ordered_slugs, today, academy_counts)
    extra_counts = extra.compute_counts()
    extra_cards = extra.tab_cards_html(extra_counts)

    # ---------------- 모눈 공책: 학군 교습비 비교 피드 + 안전 브리핑 스트립 ----------------
    fregs = tuition_feed.get("regions") or []
    f0 = fregs[0] if fregs else None
    rtab_btns = "".join(
        f'<button type="button" class="rtab{" on" if i == 0 else ""}" role="tab" aria-selected="{"true" if i == 0 else "false"}" data-ri="{i}">{E(r["label"])}</button>'
        for i, r in enumerate(fregs))
    dtab_btns = '<button type="button" class="dtab on" role="tab" aria-selected="true" data-dong="전체">전체</button>' + "".join(
        f'<button type="button" class="dtab" role="tab" aria-selected="false" data-dong="{E(d)}">{E(d)} <small>{n:,}</small></button>'
        for d, n in (f0["dongs"] if f0 else []))
    feed_meta = (
        f'<span><b>{E(f0["label"])}</b> 학원·교습소 <b class="num">{f0["n"]:,}</b>곳</span>'
        f'<span>교습비 공개 <b class="num">{f0["wt"]:,}</b>곳 · 중위 <b class="num">{fmt_won(f0["med"])}</b></span>' if f0 else "")
    feed_section = f'''<section class="feed" id="tuitionFeed" aria-label="학군 교습비 비교 피드">
  <div class="sec-head"><h2 id="feedTitle">우리 동네 과목별 교습비, 전국 평균과 비교</h2><span class="sub">지역·동네·아이 연령대를 고르면 과목별 교습비를 막대로 보여 드려요</span></div>
  {age_tabs_html("feed-age-tabs")}
  <div class="feed-panel card" style="margin-top:10px;">
    <div class="rtabs" role="tablist" aria-label="지역 선택">{rtab_btns}</div>
    <div class="dtabs" role="tablist" aria-label="동네 선택">{dtab_btns}</div>
    <div class="feed-meta" id="feedMeta">{feed_meta}<span>기준일 {E(today)}</span></div>
    <div class="subj-bars" id="feedBars">{feed_rows_html(tuition_feed, 0, "all", "전체")}</div>
    <div class="feed-foot"><a class="ff-link" id="feedGo" href="/region/{f0["slug"] if f0 else ""}.html">{E(f0["label"]) if f0 else ""} 학원 페이지에서 보기 →</a>
      <span class="ff-note">막대 세로선 = 전국 평균. 과정별 등록 교습비 중위값 기준이며 독서실 일일권·시간권과 월 120만 원 초과 과정은 뺐습니다.</span></div>
  </div>
</section>'''

    try:
        safe_idx = json.loads((DATA_DIR / "safety_index.json").read_text(encoding="utf-8"))
    except Exception:
        safe_idx = {}
    try:
        dol_idx = json.loads((DATA_DIR / "dolbom_index.json").read_text(encoding="utf-8"))
    except Exception:
        dol_idx = {}
    dc = dol_idx.get("counts") or {}
    scctv, scctv_n = safe_idx.get("cctv", 0), safe_idx.get("cctv_n", 0)
    sz_n = safe_idx.get("zones", extra_counts.get("safety", 0))
    sp_n = safe_idx.get("playgrounds", 0)
    sz_rate = (scctv / sz_n * 100) if sz_n else 0
    safety_strip = f'''<section class="safety-strip" aria-label="돌봄·도서관·스쿨존 안전 브리핑">
  <div class="sec-head"><h2>돌봄·도서관·스쿨존 안전 브리핑</h2><span class="sub">학원 밖 우리 아이가 머무는 곳 · 전국 공공데이터</span></div>
  <div class="strip-grid">
    <a class="mcard care" href="/care/">
      <span class="mc-top"><span class="mc-k">돌봄 매거진</span>
        <svg class="mc-art" viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="27" r="13" fill="#FEF3C7" stroke="#F59E0B" stroke-width="2.5"/><circle cx="16" cy="13" r="6" fill="#FDE68A" stroke="#F59E0B" stroke-width="2.5"/><circle cx="32" cy="13" r="6" fill="#FDE68A" stroke="#F59E0B" stroke-width="2.5"/><circle cx="19" cy="25" r="2" fill="#1E3A8A"/><circle cx="29" cy="25" r="2" fill="#1E3A8A"/><path d="M19 32q5 4 10 0" fill="none" stroke="#1E3A8A" stroke-width="2.5" stroke-linecap="round"/></svg></span>
      <span class="mc-t">돌봄·아동센터</span>
      <span class="mc-n num">{extra_counts.get("dolbom", 0):,}<small>곳</small></span>
      <span class="mc-d">지역아동센터 {dc.get("c", 0):,} · 초등돌봄교실 {dc.get("e", 0):,} · 공동육아나눔터 {dc.get("g", 0):,} · 아이돌봄서비스 {dc.get("p", 0):,} · 틈새돌봄 {dc.get("h", 0):,} · 청소년수련시설 {dc.get("t", 0):,}</span>
      <span class="mc-go">가까운 돌봄 찾기 →</span>
    </a>
    <a class="mcard library" href="/library/">
      <span class="mc-top"><span class="mc-k">도서관 매거진</span>
        <svg class="mc-art" viewBox="0 0 48 48" aria-hidden="true"><path d="M9 14 24 5 39 14z" fill="#1D4ED8"/><rect x="6" y="14" width="36" height="8" rx="2.5" fill="#DBEAFE" stroke="#1D4ED8" stroke-width="2.5"/><rect x="10" y="24" width="7" height="16" rx="2" fill="#fff" stroke="#1D4ED8" stroke-width="2.5"/><rect x="20.5" y="24" width="7" height="16" rx="2" fill="#fff" stroke="#1D4ED8" stroke-width="2.5"/><rect x="31" y="24" width="7" height="16" rx="2" fill="#fff" stroke="#1D4ED8" stroke-width="2.5"/><path d="M4 42h40" stroke="#1D4ED8" stroke-width="3" stroke-linecap="round"/></svg></span>
      <span class="mc-t">도서관·열람실</span>
      <span class="mc-n num">{extra_counts.get("library", 0):,}<small>곳</small></span>
      <span class="mc-d">공공·작은·어린이도서관 운영시간·휴관일·열람석·장서·대출 규정을 한눈에. 아이와 갈 동네 도서관을 찾아보세요.</span>
      <span class="mc-go">동네 도서관 찾기 →</span>
    </a>
    <a class="mcard safety" href="/safety/">
      <span class="mc-top"><span class="mc-k">스쿨존 주의</span>
        <svg class="mc-art" viewBox="0 0 48 48" aria-hidden="true"><rect x="17" y="3" width="14" height="25" rx="6" fill="#1E293B"/><circle cx="24" cy="10" r="3.2" fill="#FB7185"/><circle cx="24" cy="16.5" r="3.2" fill="#FCD34D"/><circle cx="24" cy="23" r="3.4" fill="#34D399"/><path d="M24 28v14" stroke="#1E3A8A" stroke-width="3" stroke-linecap="round"/><rect x="2" y="40" width="44" height="7" rx="3" fill="#FB7185"/><path d="M8 41l4 5M18 41l4 5M28 41l4 5M38 41l4 5" stroke="#fff" stroke-width="2.5"/></svg></span>
      <span class="mc-t">어린이보호구역 · 스쿨존</span>
      <span class="mc-n num">{sz_n:,}<small>곳</small></span>
      <span class="mc-d">CCTV 설치 {scctv:,}곳({sz_rate:.0f}%) · CCTV {scctv_n:,}대. 어린이놀이시설 <b>{sp_n:,}</b>곳도 함께 — 통학로 CCTV·보호구역 도로폭·놀이터 좌표까지 확인하세요.</span>
      <span class="mc-alert">⚠️ 스쿨존 CCTV {scctv:,}곳 ({scctv_n:,}대)</span>
      <span class="mc-go">우리 아이 통학로 확인 →</span>
    </a>
  </div>
</section>'''

    # ---------------- 메인 페이지 ----------------
    quick_stats = (
        '<div class="quick-stats num" aria-label="전체 통계">'
        f'<span>전국 학원·교습소 <b>{total_count:,}</b>곳</span>'
        f'<span>교습비 공개 <b>{total_with_tuition:,}</b>곳 ({total_with_tuition / total_count * 100:.1f}%)</span>'
        f'<span>시·군·구 <b>{total_regions}</b>개</span>'
        f'<span>등록 정보 <b>2026년 12월</b></span></div>')

    qchips = "".join(f'<button class="pq" type="button" data-q="{E(qq)}">#{E(qq)}</button>' for qq in POPULAR_Q)

    # 과목별로 찾기 카드
    subj_cards = []
    for k in SUBJECT_SHOWCASE:
        tot = kw_totals.get(k, 0)
        if not tot:
            continue
        subj_cards.append(
            f'<a class="subjcard" href="/?q={E(k)}" data-q="{E(k)}"><b>{E(k)}</b>'
            f'<span class="sc-n num">{tot:,}곳</span><span class="sc-go">지역별로 보기 →</span></a>')
    subject_html = (
        '<section class="showcase" aria-label="과목별로 찾기">'
        '<div class="sec-head"><h2>과목별로 찾기</h2><span class="sub">전국 등록 학원·교습소 수 · 누르면 내 주변부터 찾아드려요</span></div>'
        f'<div class="subjgrid">{"".join(subj_cards)}</div></section>')

    # 전남·광주 우선 지역 칩
    pri_chips = []
    for (sido, sigungu), arr in ordered_regions:
        if sido not in PRIORITY_SIDOS:
            continue
        st = region_stats[(sido, sigungu)]
        pri_chips.append(
            f'<a class="region-chip pri" href="/region/{st["slug"]}.html" data-name="{E(sido + " " + sigungu)}">'
            f'{E(sigungu)} <small>{st["count"]:,}곳</small></a>')
    priority_html = (
        '<section aria-label="전남·광주 우선 지역" style="margin-top:8px;">'
        '<div class="sec-head" id="priority"><h2>전남·광주 우선 지역</h2>'
        '<span class="sub">우리동네+ · 전남 22개 시·군 + 광주 5개 구</span></div>'
        f'<div class="region-grid" id="priorityGrid">{"".join(pri_chips)}</div></section>')

    # 대표 지역 빠른 링크(전국)
    feat_links = []
    for sido, sigungu in FEATURED_REGIONS:
        st = region_stats.get((sido, sigungu))
        if not st:
            continue
        feat_links.append(f'<a class="ql" href="/region/{st["slug"]}.html">{E(sigungu)} <span>{E(SIDO_SHORT.get(sido, sido))} · {st["count"]:,}곳</span></a>')
    featured_html = '<div class="quicklinks" aria-label="대표 지역 바로가기">' + "".join(feat_links) + '</div>'

    sido_cards = []
    for st in sido_stats:
        pct = st["count"] / max_sido * 100
        sido_cards.append(
            f'<a class="sido-card card" href="#sido-{slugify(st["sido"])}">'
            f'<div class="top"><span class="nm">{E(st["sido"])}</span><span class="cnt num">{st["count"]:,}곳</span></div>'
            f'<div class="bar"><i style="width:{pct:.1f}%"></i></div>'
            f'<div class="meta">{st["regions"]}개 시군구 · 교습비 공개 {st["with_tuition"]:,}곳</div></a>')
    sido_grid = '<div class="sido-grid">' + "".join(sido_cards) + '</div>'

    region_blocks = []
    for st in sido_stats:
        sido = st["sido"]
        sub = sorted(
            [((s, sg), region_stats[(s, sg)]) for (s, sg) in regions if s == sido],
            key=lambda x: (-x[1]["count"], x[0][1]),
        )
        chips = []
        for (s, sg), rst in sub:
            chips.append(
                f'<a class="region-chip{" pri" if sido in PRIORITY_SIDOS else ""}" href="/region/{rst["slug"]}.html" data-name="{E(sido + " " + sg)}">'
                f'{E(sg)} <small>{rst["count"]:,}곳</small></a>')
        region_blocks.append(
            f'<div class="sido-block" id="sido-{slugify(sido)}">'
            f'<h3>{E(sido)} <span>{st["count"]:,}곳 · {st["regions"]}개 시군구</span>'
            f'<a href="/?q={E(SIDO_SHORT.get(sido, sido))}">전체 검색 →</a></h3>'
            f'<div class="region-grid">{"".join(chips)}</div></div>')

    home_faq = [
        ("교습비가 학원마다 다른 이유는 무엇인가요?",
         "<p>같은 과목이라도 학원이 운영하는 과정의 <b>대상(유아·초등·중·고·성인), 주당 수업 횟수, 1회 수업 시간, 반 인원</b>에 따라 교습비가 다릅니다. 이 사이트는 교육청에 등록·신고된 과정별 교습비를 그대로 보여 주므로, 학원을 고를 때 같은 유형의 과정끼리 비교하는 것이 좋습니다.</p>"),
        ("독서실 일일권·직업과정 총액이 섞여 보이는데요?",
         "<p>일부 교육청 자료에는 독서실의 <b>1일권·1시간권</b>(예: 4,000원)이나 직업·자격증 과정의 <b>전체 기간 총액</b>이 함께 등록되어 있습니다. 카드의 금액 범위가 실제 월 수강료와 다를 수 있으니 학원 상세의 과정별 표와 교습비 해석 안내를 확인하고, 목록의 <b>'독서실 제외'</b> 필터를 활용해 보세요.</p>"),
        ("목록의 금액은 어떤 기준인가요?",
         "<p>카드에는 해당 학원이 공개한 교습비의 <b>최저~최고 범위</b>를 표시하고, 시세 차트와 비교함의 <b>중위값</b>은 과정별 교습비를 줄 세웠을 때 가운데에 오는 금액입니다. 평균보다 극단값의 영향을 덜 받습니다.</p>"),
        ("『우리동네좋은학원』은 어떤 데이터를 쓰나요?",
         "<p>교육부 나이스(NEIS) 학원·교습소 현황, 한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」, 그리고 <b>15개 시·도교육청 공개 파일데이터</b>(세종특별자치시교육청은 파일데이터를 내지 않아 NEIS만 반영, 광주·전남은 전남광주통합특별시교육청으로 통합)를 정리했습니다. 자세한 출처와 기준은 <a href=\"/about.html\">데이터 안내</a>에서 확인할 수 있습니다.</p>"),
    ]
    faq_blocks = "".join(
        f'<details{" open" if i == 0 else ""}><summary>{E(qq)}</summary><div class="faq-a">{aa}</div></details>'
        for i, (qq, aa) in enumerate(home_faq))
    faq_html = f'<h2 id="faq">자주 묻는 질문 <span class="h2-sub">학원비·교습비 비교</span></h2><div class="faq">{faq_blocks}</div>'

    hub_promo = (
        '<a class="hubpromo" href="https://hub.jeonnampost.kr" title="우리동네+ 통합 허브 — 17개 생활 정보 사이트 통합검색">'
        '<span class="hubpromo-ic" aria-hidden="true">🧭</span>'
        '<span class="hubpromo-tx"><b>우리동네+</b> 학원 말고 병원·배편·지원금·맛집도 찾으세요? '
        '<span class="hubpromo-go">통합검색 17개 무료 →</span></span></a>')

    home_header = (
        f'<a class="skip" href="#main">본문 바로가기</a><header class="top home"><div class="top-in">{BRAND}'
        f'<div class="top-right">{XL.nav_html("academy", "right")}{TOP_PILLS}<a class="top-link" href="/about.html">데이터 안내</a>'
        f'<span class="std-badge num">전국 {total_count:,}곳 · 기준일 {today}</span></div></div>'
        f'<div class="top-search"><div class="hsearch" role="search"><span class="bs-ic">{SEARCH_ICON}</span>'
        f'<input id="q" type="search" placeholder="지역·과목·동네 검색 (예: 목포 수학, 강남구 영어, 옥암동)" autocomplete="off" aria-label="지역·과목·동네 검색" aria-controls="qd" aria-expanded="false">'
        f'<button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button>'
        f'<div id="qd" role="listbox" aria-label="검색 결과"></div></div>'
        f'<div class="locbar" data-locbar></div></div></header>'
        f'{ptabs_html("academy")}<div class="wrap" id="main">')

    index_body = (
        home_header
        + LC.bar(
            "if(window.AGeo){ window.AGeo.activate().catch(function(){}); } else { var q=document.querySelector('[data-loctog=\"near\"]'); if(q) q.click(); }",
            "var G=window.AGeo; if(!G) return null; var st=G.state(); if(!st.coords||st.mode!=='near') return null; var a=G.active(); return {label:(a&&a.primary&&a.primary.sigungu)||''};",
            "window.addEventListener('ageo', sync);",
        )
        + f"""
<section class="hero nb-hero">
  <div class="nb-hero-txt">
    <p class="eyebrow">🎒 우리 동네 좋은 학원 · 모눈 공책 학군 매거진</p>
    <h1>아이 학원비, <em class="hl">모눈 공책</em>에 적듯<br>한눈에 비교</h1>
    <p class="lead">학교·급식·학사일정, 학원·교습비, 유치원, 도서관, 돌봄·아동센터, 어린이보호구역까지 전국 <b class="num">{total_count:,}곳</b> 학원·교습소를 포함한 우리 동네 교육 정보를 시·군·구별로 한 곳에서 찾아보세요. 내 위치를 켜면 가까운 곳부터 먼저 보여 드립니다.</p>
    <div class="pqchips" aria-label="인기 검색어">{qchips}</div>
    {quick_stats}
  </div>
  <figure class="nb-hero-art"><img src="/brand/hero-notebook.svg?v={ICON_VERSION}" width="640" height="440" alt="" aria-hidden="true" decoding="async"></figure>
</section>
<section class="nearhome-wrap" id="nearHome" aria-live="polite" hidden></section>
<section class="instant-wrap" id="instantList" aria-live="polite" hidden aria-label="내 위치 기준 가까운 학원 목록"></section>
{feed_section}
{safety_strip}
{hub_promo}
{subject_html}
{extra_cards}
{ad_slot("Google AdSense 광고 영역 (메인)")}
<div class="sec-head" id="regions"><h2>전국 시·군·구 학원 찾기</h2>
<span class="sub">총 {total_regions}개 지역 · 지역명으로 바로 걸러 보세요</span></div>
{featured_html}
<div class="tools"><div class="rfilter"><span class="bs-ic"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/></svg></span>
<input id="rq" type="search" placeholder="지역명으로 빠르게 찾기 (예: 목포, 강남, 수원)" autocomplete="off" aria-label="지역명 필터"><button type="button" class="bs-clear" data-clear="rq" aria-label="지역명 지우기" style="right:6px;width:28px;height:28px;font-size:16px">×</button></div>
<span id="rcount" class="num">{total_regions}개 지역</span></div>
{priority_html}
<div class="sec-head"><h2>시·도별 현황</h2><span class="sub">교육청 등록 기준 · 2026년 12월</span></div>
{sido_grid}
<div class="sec-head" style="margin-top:34px;"><h2>전국 시·군·구 전체 목록</h2><span class="sub">많은 순</span></div>
{''.join(region_blocks)}
{faq_html}
<div class="card source-box">
  <h2>데이터 안내</h2>
  <ul>
    <li><strong>학원 현황·교습비:</strong> 교육부 나이스(NEIS) 학원·교습소 현황(2026년 12월 수집)과 각 시·도교육청 공개 파일데이터(2025~2026년 기준)</li>
    <li><strong>전국 시설 현황 보강·교차 확인:</strong> 한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」(2026-04-30 기준) — 전화번호·정원 등 누락 항목 보충</li>
    <li>교습비는 교육청에 등록·신고된 과정별 금액이며, 교재비·모의고사비 등은 별도일 수 있습니다. 실제 수강료는 학원에 직접 확인하세요.</li>
    <li>보다 자세한 기준과 출처는 <a href="/about.html">데이터 안내</a> 페이지에 정리했습니다.</li>
  </ul>
</div>
<script>{HOME_JS}{FEED_JS}</script>
"""
        + footer_html(today, active="academy")
    )

    ld_home = {
        "@context": "https://schema.org", "@type": "WebSite", "name": BRAND_NAME, "url": f"{SITE_URL}/", "inLanguage": "ko",
        "potentialAction": {"@type": "SearchAction", "target": f"{SITE_URL}/?q={{search_term_string}}", "query-input": "required name=search_term_string"},
    }
    (DIST_DIR / "index.html").write_text(
        page_shell(
            f"{BRAND_NAME} | 전국 학원·교습소 교습비 비교 (수학·영어·피아노·미술·코딩)",
            f"전국 {total_count:,}곳 학원·교습소의 교육청 등록 교습비와 과정·주소·정원을 시·군·구별로 비교하세요. 내 위치 기준 가까운 순, 과목별 검색, 학원 나란히 비교·찜 기능. 교습비 공개 {total_with_tuition:,}곳.",
            f"{SITE_URL}/", index_body, json_ld=ld_home),
        encoding="utf-8")

    # ---------------- 지역 페이지 235 ----------------
    for key, arr in ordered_regions:
        st = region_stats[key]
        html_text = build_region_page(key, arr, st, coords, regions, region_stats, ordered_regions, today, {},
                                      national=national_subjects)
        (REGION_DIR / f"{st['slug']}.html").write_text(html_text, encoding="utf-8")

    # ---------------- 정적 페이지 ----------------
    def static_page(title: str, desc: str, body_html: str, path: str) -> str:
        crumbs = [("홈", "/"), (title, "")]
        body = top_html(crumbs, active="academy", today=today) + f'<article class="card" style="padding:26px;">{body_html}</article>' + footer_html(today, active="academy")
        return page_shell(f"{title} | {BRAND_NAME}", desc, f"{SITE_URL}/{path}", body)

    about_body = f"""
<h1 style="margin:0 0 8px;font-size:24px;letter-spacing:-.02em;">데이터 안내</h1>
<p><strong>{BRAND_NAME}</strong>은 전국 학원·교습소의 교육청 등록 현황과 교습비를 시·군·구별로 찾아볼 수 있게 정리한 공개 정보 아카이브입니다. 우리동네+ 생활포털이 운영합니다.</p>
<h2 style="font-size:18px;margin:22px 0 8px;">수록 현황</h2>
<ul>
  <li>총 등록 학원·교습소: <strong>{total_count:,}곳</strong> (학원 {sum(1 for a in items if a['type']=='학원'):,}곳 · 교습소 {sum(1 for a in items if a['type']=='교습소'):,}곳)</li>
  <li>교습비 공개: <strong>{total_with_tuition:,}곳</strong> ({total_with_tuition / total_count * 100:.1f}%)</li>
  <li>지역: 전국 <strong>{total_regions}개 시·군·구</strong> · {len(sido_stats)}개 시·도</li>
  <li>기준일: {today} 수집 · 데이터 ⓒ 공공데이터포털 및 각 시·도교육청</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">통합 탭 구성</h2>
<ul>
  <li><strong>🎓 학원·교습비</strong> (<a href="/">/</a>) — 전국 학원·교습소 교습비 아카이브</li>
  <li><strong>🧸 돌봄·아동센터</strong> (<a href="/care/">/care/</a>) — 전국 지역아동센터·초등돌봄교실(학교알리미)·공동육아나눔터·아이돌봄서비스 제공기관·틈새돌봄·청소년수련시설 (공공데이터포털 · 학교알리미)</li>
  <li><strong>🏫 학교·급식·학사</strong> (<a href="/schools/">/schools/</a>) — 전국 초·중·고·특수학교 기본정보, 이번 주 급식 식단(알레르기 표시), 이번 달·다음 달 학사일정 (교육부 나이스 NEIS)</li>
  <li><strong>🌱 유치원</strong> (<a href="/kids/">/kids/</a>) — 전국 유치원 설립유형·정원·원아·통학차량·방과후 과정·교직원·급식 운영 (유치원알리미 공시정보)</li>
  <li><strong>📚 도서관·열람실</strong> (<a href="/library/">/library/</a>) — 전국 공공·작은·어린이도서관 운영시간·휴관일·열람석·장서·대출 규정 (전국도서관표준데이터)</li>
  <li><strong>🚸 안전·놀이터</strong> (<a href="/safety/">/safety/</a>) — 전국 어린이보호구역(스쿨존) 14,162곳의 CCTV 설치 여부·대수·관할경찰서·도로폭·좌표 + 행정안전부 어린이놀이시설 85,547곳의 설치장소·설치일·운영상태·좌표. 학교·유치원 카드와 상세 화면에 <b>🚸 어린이보호구역 · CCTV N대</b> 배지로 표시 (전국어린이보호구역표준데이터)</li>
  <li><strong>⚽ 체육시설</strong> (<a href="/care-sports/">/care-sports/</a>) — 전국 체육시설(정상운영) 117,958곳. 돌봄 시설은 위 🧸 돌봄·아동센터 탭에서 유형별로 봅니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">편리한 기능</h2>
<ul>
  <li><strong>내 위치 기준 가까운 순</strong> — 📍 내 위치 기준을 누르면 가까운 시·군·구를 자동으로 찾아 검색 결과·지역 바로가기에서 우선 보여 드립니다. 위치는 브라우저에만 저장됩니다.</li>
  <li><strong>과목·동네·학년 스마트 필터</strong> — 유아·초등, 중·고등, 영어·수학, 예체능, 코딩, <b>독서실 제외</b> 필터와 동네(읍·면·동) 칩으로 빠르게 좁혀 볼 수 있습니다.</li>
  <li><strong>분야별 교습비 시세 차트</strong> — 시·군·구 페이지 상단에서 분류별 학원 수와 교습비 중위값을 막대로 비교합니다.</li>
  <li><strong>학원 나란히 비교(최대 4곳)</strong> — 카드의 ⚖️ 비교를 눌러 분류·과정 수·최저/중위/최고 교습비·정원·동네·전화·출처를 표로 비교합니다.</li>
  <li><strong>★ 찜한 곳 모아보기 (탭 통합)</strong> — 학원·돌봄·아동센터·학교·유치원·도서관·체육시설·어린이보호구역의 카드와 상세 화면에서 <b>★ 찜</b>을 누르면 상단 ★ 찜에 구분 배지와 함께 한곳에 모입니다. 학원은 상담 메모도 남기고 브라우저에 저장해 다시 볼 수 있습니다.</li>
  <li><strong>상세 모달</strong> — 과정별 교습비 표, 교습비 해석 안내, 네이버 지도·카카오맵·전화 걸기·링크 복사, 학원 상담 전 체크리스트 5가지를 제공합니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">데이터 출처</h2>
<ul>
  <li><strong>교육부 나이스(NEIS) 학원·교습소 현황</strong> — 17개 시·도교육청의 학원·교습소 지정 현황과 교습비 공개 내용(과정별 교습비, 정원, 주소, 전화번호)</li>
  <li><strong>한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」</strong> (공공데이터포털, 2026-04-30 기준) — 전국 시설 현황 보강(전화번호·정원·교습과정) 및 교차 확인</li>
  <li><strong>시·도교육청 파일데이터</strong>(공공데이터포털 및 교육청 자료실, <b>15개 교육청</b> — 세종특별자치시교육청은 파일데이터 미제공으로 NEIS만 반영, 광주·전남은 전남광주통합특별시교육청으로 통합) — 서울특별시교육청, 부산광역시교육청, 대구광역시교육청, 인천광역시교육청(동부), 대전광역시교육청, 울산광역시교육청, 경기도교육청, 강원특별자치도교육청, 충청북도교육청, 충청남도교육청, 전북특별자치도교육청, 전남광주통합특별시교육청(전남·광주), 경상북도교육청, 경상남도교육청, 제주특별자치도교육청</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">교습비 읽는 법</h2>
<ul>
  <li>교습비는 교육청에 등록·신고된 <strong>과정별 금액</strong>입니다. 과정마다 기간·주당 횟수·대상이 달라 금액이 다릅니다.</li>
  <li>목록의 금액은 해당 학원에서 공개한 교습비의 <strong>최저~최고 범위</strong>이며, 카드를 누르면 과정별 금액을 볼 수 있습니다.</li>
  <li>교재비·모의고사비·재료비·급식비·차량비 등은 포함되지 않을 수 있으므로 실제 수강료는 학원에 직접 확인하세요.</li>
  <li><strong>독서실 일일권·시간권</strong>(예: 4,000원)이나 <strong>직업과정 전체 기간 총액</strong>이 섞여 있을 수 있습니다. 과정명과 단위를 확인하고 시세 차트·목록에서는 '독서실 제외' 필터를 활용하세요.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">유의사항</h2>
<ul>
  <li>본 사이트는 공개된 자료를 정리한 것으로, 학원의 폐원·개명·이전·교습비 변경이 반영되지 않았을 수 있습니다.</li>
  <li>정보의 정확성을 보장하지 않으며, 수강 계약 전 학원과 교육청에 최신 정보를 확인하시기 바랍니다.</li>
  <li>문의: <a href="mailto:{E(CONTACT_EMAIL)}">{E(CONTACT_EMAIL)}</a></li>
</ul>
"""
    privacy_body = f"""
<h1 style="margin:0 0 8px;font-size:24px;letter-spacing:-.02em;">개인정보처리방침</h1>
<p><strong>시행일: 2026-12-22</strong></p>
<p><strong>{BRAND_NAME}</strong>(이하 '사이트')는 회원가입이나 로그인 없이 이용할 수 있으며, 이용자가 직접 입력한 개인정보를 서버에 수집·저장하지 않습니다.</p>
<h2 style="font-size:18px;margin:22px 0 8px;">1. 수집·이용하는 정보</h2>
<ul>
  <li><strong>브라우저 저장소(localStorage)</strong> — <code>aa_fav_v2</code>(★ 찜한 학원·학교·유치원·도서관·체육·돌봄·안전 시설과 상담 메모), <code>aa_cmp_v1</code>(⚖️ 비교함, 최대 4곳), <code>ag_geo_v1</code>(설정한 위치 좌표·지역명), <code>ag_geo_mode_v1</code>(위치 기준 사용 여부). 검색어·찜·상담 메모·비교함·위치 좌표 등 입력·선택 내용은 이용자 브라우저(localStorage) 안에서만 처리되며 사이트 서버로 전송·저장되지 않습니다. 브라우저 데이터를 지우면 함께 삭제됩니다. (이전 버전 찜 키 <code>aa_fav_v1</code>은 처음 읽을 때 <code>aa_fav_v2</code>로 자동 이전됩니다.)</li>
  <li><strong>위치정보</strong> — 현재 위치 기능은 이용자가 ‘📍 내 위치 기준’을 눌렀을 때만 브라우저 위치 권한을 요청하며, 가까운 시·군·구를 찾고 가까운 순으로 정렬하는 데에만 사용합니다. 받은 좌표는 브라우저 localStorage에만 저장되며 서버로 보내지 않습니다. 권한을 허용하지 않아도 시·군·구를 직접 골라 모든 기능을 쓸 수 있습니다.</li>
  <li><strong>자동 생성 정보(서버 접속 기록)</strong> — IP 주소, 브라우저·기기 정보, 요청 일시, 방문 주소가 Cloudflare Pages 호스팅을 통해 페이지를 제공하고 보안을 처리하는 과정에서 호스팅 사업자가 자동으로 처리합니다. 사이트 운영자가 이를 회원 정보로 보관하지 않습니다.</li>
  <li><strong>문의 이메일</strong> — 보내신 이메일 주소와 문의 내용은 정정 요청·오류 제보에 답변하기 위해서만 사용합니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">2. 이용 목적</h2>
<ul>
  <li>전국 학원·교습소 교습비, 학교·급식·학사일정, 유치원, 도서관, 돌봄·아동센터, 체육시설, 어린이보호구역 검색과 안내</li>
  <li>내 위치(또는 고른 시·군·구) 기준 가까운 순 정렬</li>
  <li>★ 찜·상담 메모·⚖️ 비교함 같은 편의 기능과 정정 요청·문의 응대</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">3. 보유·이용 기간</h2>
<ul>
  <li>브라우저에 저장되는 찜·상담 메모·비교함·위치는 <strong>이용자가 삭제하거나 브라우저 사이트 데이터를 지울 때까지</strong> 이용자 기기에 남습니다.</li>
  <li>서버 접속 기록은 Cloudflare의 보존 정책에 따라 일정 기간 보관 후 삭제됩니다.</li>
  <li>문의 이메일은 답변이 끝난 뒤 지체 없이 파기합니다(관계 법령에 따라 보존이 필요한 경우 해당 기간만 보관).</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">4. 제3자 제공</h2>
<p>사이트는 이용자의 개인정보를 제3자에게 제공·판매하지 않습니다. 다만 법령에 따라 수사기관 등이 적법한 절차로 요구하는 경우에는 예외로 합니다.</p>
<h2 style="font-size:18px;margin:22px 0 8px;">5. 개인정보 처리 위탁·외부 서비스</h2>
<ul>
  <li><strong>Cloudflare, Inc.(Cloudflare Pages)</strong> — 정적 웹사이트 호스팅·전송·보안(HTTPS) 처리</li>
  <li><strong>jsDelivr</strong> — 웹폰트(Pretendard) 파일 전송</li>
  <li><strong>Google Fonts</strong> — 웹폰트(Gowun Dodum) 파일 전송</li>
  <li>지도 버튼(네이버 지도·카카오맵)은 이용자가 누를 때만 해당 사이트로 이동하며, 그때부터는 해당 사업자의 개인정보처리방침이 적용됩니다.</li>
  <li>본 사이트는 현재 Google AdSense를 비롯한 제3자 광고·분석 스크립트를 넣지 않았습니다. 향후 광고를 게재할 경우 Google 등 광고 사업자가 쿠키를 사용할 수 있으며, 그 전에 이 방침을 고쳐 알려 드립니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">6. 쿠키·로컬 저장소 안내</h2>
<ul>
  <li>사이트는 <strong>자체 쿠키를 설정하지 않습니다.</strong></li>
  <li>편의 기능을 위해 브라우저 <strong>localStorage</strong>(<code>aa_fav_v2</code>, <code>aa_cmp_v1</code>, <code>ag_geo_v1</code>, <code>ag_geo_mode_v1</code>)만 사용합니다.</li>
  <li>값들은 브라우저 설정의 ‘사이트 데이터 삭제’로 언제든 지울 수 있고, 브라우저의 위치 권한도 설정에서 거부·취소할 수 있습니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">7. 이용자의 권리와 행사 방법</h2>
<ul>
  <li>이용자는 언제든지 브라우저에 저장된 찜·상담 메모·비교함·위치를 확인·변경·삭제할 수 있습니다.</li>
  <li>문의 이메일로 보내신 내용의 열람·정정·삭제를 요청할 수 있으며, 요청을 받으면 지체 없이 처리합니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">8. 파기 절차</h2>
<ul>
  <li>브라우저에 저장된 정보는 이용자가 삭제하거나 브라우저 데이터를 지울 때 즉시 파기됩니다.</li>
  <li>서버에 별도로 보관하는 이용자 개인정보는 없습니다. 문의 이메일은 답변 완료 후 지체 없이 삭제합니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">9. 안전성 확보 조치</h2>
<ul>
  <li>사이트는 HTTPS로만 제공되며, 위치·찜·비교 기록을 서버에 저장하지 않는 구조로 운영합니다.</li>
  <li>회원 계정·비밀번호를 받지 않으므로 비밀번호 유출 위험이 없습니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">10. 개인정보보호책임자</h2>
<ul>
  <li>성명: 김동균</li>
  <li>소속: 바른유통 개인사업자</li>
  <li>연락처: <a href="mailto:{E(CONTACT_EMAIL)}">{E(CONTACT_EMAIL)}</a> / <a href="tel:010-3635-6777">010-3635-6777</a></li>
</ul>
<p>개인정보 처리에 관한 일반 문의: <a href="mailto:{E(CONTACT_EMAIL)}">{E(CONTACT_EMAIL)}</a></p>
<h2 style="font-size:18px;margin:22px 0 8px;">11. 아동의 개인정보</h2>
<p>사이트는 만 14세 미만 아동의 개인정보를 의도적으로 수집하지 않습니다. 회원가입이 없으므로 아동의 개인정보가 서버에 저장되지 않습니다.</p>
<h2 style="font-size:18px;margin:22px 0 8px;">12. 개인정보처리방침의 변경</h2>
<p>법령이나 서비스 내용이 바뀌면 이 방침을 수정할 수 있습니다. 중요한 변경이 있을 때는 이 페이지에 변경 내용과 시행일을 게시합니다.</p>
<p><strong>시행일: 2026-12-22</strong></p>
"""
    privacy_title = "개인정보처리방침"
    about_page = static_page("데이터 안내", f"{BRAND_NAME} 데이터 출처와 교습비 기준 안내", about_body, "about.html").replace(
        f"<title>데이터 안내 | {BRAND_NAME}</title>", f"<title>데이터 안내 | {BRAND_NAME}</title>")
    (DIST_DIR / "about.html").write_text(about_page, encoding="utf-8")
    (DIST_DIR / "privacy.html").write_text(static_page("개인정보처리방침", f"{BRAND_NAME} 개인정보처리방침", privacy_body, "privacy.html"), encoding="utf-8")
    notfound_body = (top_html([("홈", "/"), ("페이지를 찾을 수 없습니다", "")], active="academy", today=today)
                     + '<article class="card" style="padding:26px;"><h1 style="margin-top:0;font-size:24px;">페이지를 찾을 수 없습니다</h1>'
                       f'<p>주소를 다시 확인하거나 <a href="/">홈</a>에서 지역·과목을 검색해 보세요.</p>'
                       f'<p class="note">{BRAND_NAME} · 우리동네+ 생활포털 · <a href="mailto:{E(CONTACT_EMAIL)}">{E(CONTACT_EMAIL)}</a></p></article>'
                     + footer_html(today, active="academy"))
    (DIST_DIR / "404.html").write_text(
        page_shell(f"페이지를 찾을 수 없습니다 (404) | {BRAND_NAME}", "요청하신 페이지를 찾을 수 없습니다.", f"{SITE_URL}/404.html", notfound_body),
        encoding="utf-8")

    if ADSENSE_CLIENT:
        pub_id = ADSENSE_CLIENT.replace("ca-", "")
        (DIST_DIR / "ads.txt").write_text(f"google.com, {pub_id}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")

    # ---------------- PWA manifest ----------------
    manifest = {
        "id": "/",
        "name": f"{BRAND_NAME} — 전국 학원·학교·급식·유치원·도서관·돌봄·안전",
        "short_name": BRAND_NAME,
        "description": "전국 학원·교습소 교습비, 학교·급식·학사일정, 유치원, 도서관, 돌봄·아동센터, 어린이보호구역(스쿨존)을 시·군·구별로 비교하는 우리동네 교육·돌봄·안전 통합 정보",
        "lang": "ko", "dir": "ltr", "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#FFFDF7", "theme_color": "#1D4ED8",
        "categories": ["education", "utilities"],
        "icons": [
            {"src": f"/icon-192.png?v={ICON_VERSION}", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": f"/icon-512.png?v={ICON_VERSION}", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": f"/icon-maskable-192.png?v={ICON_VERSION}", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": f"/icon-maskable-512.png?v={ICON_VERSION}", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    (DIST_DIR / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- .html 확장자 정리 (2026-12-31 SEO 1단계) ----------------
    # Cloudflare Pages 가 *.html → 확장자 없는 주소로 308 하므로, 내부 링크·canonical·JSON-LD·og:url 도
    # 확장자 없는 주소로 맞춘다(원형 리디렉트 제거). 파일 이름(xxx.html)은 그대로 둔다.
    n_hit = 0
    for _p in DIST_DIR.rglob("*.html"):
        _t = _p.read_text(encoding="utf-8")
        _t2 = re.sub(r'\.html(?=[#?"\'])', '', _t)
        if _t2 != _t:
            _p.write_text(_t2, encoding="utf-8")
            n_hit += 1
    print(f"  .html 확장자 정리: {n_hit}개 HTML")

    # ---------------- sitemap / robots ----------------
    urls = [f"{SITE_URL}/", f"{SITE_URL}/about", f"{SITE_URL}/privacy"]
    urls += extra_urls
    for key, _arr in sorted(ordered_regions, key=lambda kv: (sido_key(kv[0][0]), kv[0][1])):
        urls.append(f"{SITE_URL}/region/{region_stats[key]['slug']}")
    entries = "\n".join(f"  <url><loc>{html.escape(u)}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    (DIST_DIR / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}\n</urlset>\n',
        encoding="utf-8")
    (DIST_DIR / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")

    # ---------------- 결과 요약 ----------------
    dist_files = [p for p in DIST_DIR.rglob("*") if p.is_file()]
    dist_size = sum(p.stat().st_size for p in dist_files)
    print(f"빌드 완료: 지역 {len(regions)}개 + 학원 {len(items):,}곳 → dist 파일 {len(dist_files)}개 ({dist_size / 1e6:.1f}MB)")
    print(f"  index.html / region/*.html {len(list(REGION_DIR.glob('*.html')))}개 / data/*.json {len(list(DATA_DIR.glob('*.json')))}개")
    print(f"  search_index.json {((DATA_DIR / 'search_index.json').stat().st_size) / 1024:.0f}KB · regions_geo.json {((DATA_DIR / 'regions_geo.json').stat().st_size) / 1024:.0f}KB")
    biggest = sorted(dist_files, key=lambda p: p.stat().st_size, reverse=True)[:5]
    print("  큰 파일:", ", ".join(f"{p.relative_to(DIST_DIR)} {p.stat().st_size / 1e6:.2f}MB" for p in biggest))
    print(f"  CSS v{CSS_VERSION} · JS v{JS_VERSION}")


if __name__ == "__main__":
    main()
