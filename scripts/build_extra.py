#!/usr/bin/env python3
"""우리동네좋은학원 5탭 확장 빌더.

  /schools/      학교·급식·학사  (NEIS 학교기본정보·급식식단·학사일정)
  /kids/         유치원          (유치원알리미 공시정보)
  /library/      도서관·열람실    (전국도서관표준데이터)
  /care-sports/  체육·돌봄        (전국체육시설 + 지역아동센터 + 청소년수련시설)
  /data/search_hub.json          통합 검색 인덱스(AHub)

각 탭은 학원 탭과 같은 구조를 쓴다: 시·군·구 235개 정적 페이지 + 지역별 JSON lazy fetch,
AGeo 내 위치 기준 가까운 순, 큰 검색창, 모바일 하단 5탭.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import build_academy_site as base

ROOT = base.ROOT
DIST = base.DIST_DIR
DATA = base.DATA_DIR
E = base.E

SCHOOLS_DIR = DIST / "schools"
KIDS_DIR = DIST / "kids"
LIB_DIR = DIST / "library"
CARE_DIR = DIST / "care-sports"
# 옛 행정구역 슬러그 → 현행 슬러그 (2026-12-22 #19: 연기군→세종, 경북 군위군→대구)
OLD_SLUG_MAP = {"충청남도-연기군": "세종특별자치시-세종특별자치시", "경상북도-군위군": "대구광역시-군위군"}


def norm_slug(slug: str) -> str:
    return OLD_SLUG_MAP.get(slug, slug)


DOLBOM_DIR = DIST / "care"
SAFETY_DIR = DIST / "safety"
D_SCHOOLS = DATA / "schools"
D_KIDS = DATA / "kids"
D_LIB = DATA / "library"
D_CARE = DATA / "care"
D_DOLBOM = DATA / "dolbom"
D_SAFETY = DATA / "safety"

SIDO_ORDER = base.SIDO_ORDER
SIDO_SHORT = base.SIDO_SHORT
PRIORITY_SIDOS = base.PRIORITY_SIDOS
FEATURED_REGIONS = base.FEATURED_REGIONS
BRAND = base.BRAND_NAME
SITE = base.SITE_URL

# ---------------------------------------------------------------------------
# 추가 CSS
# ---------------------------------------------------------------------------
EXTRA_CSS = r"""
/* 5탭 내비게이션 */
.ptabs{display:flex;gap:6px;overflow-x:auto;max-width:1080px;margin:0 auto;padding:2px 16px 10px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.ptabs::-webkit-scrollbar{display:none}
.ptab{display:inline-flex;align-items:center;gap:5px;padding:8px 13px;border-radius:999px;border:1px solid var(--border);background:#fff;color:#334155;text-decoration:none;font-size:13px;font-weight:800;white-space:nowrap;line-height:1.3;min-height:36px}
.ptab:hover{border-color:var(--forest-line);background:var(--forest-soft);color:var(--forest-d)}
.ptab.on{background:var(--forest);border-color:var(--forest-d);color:#fff;box-shadow:0 8px 16px -10px rgba(30,58,95,.9)}
.ptab .pti{font-size:14px;line-height:1}
@media(max-width:480px){.ptabs{padding:2px 14px 8px}}
/* 홈 5탭 카드 */
.tabgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:10px 0 22px}
@media(min-width:760px){.tabgrid{grid-template-columns:repeat(4,minmax(0,1fr))}}
.tabcard{display:flex;flex-direction:column;gap:3px;background:#fff;border:1px solid var(--border);border-radius:15px;padding:14px 16px 12px;text-decoration:none;box-shadow:0 1px 2px rgba(22,35,58,.03);transition:transform .15s,border-color .15s,box-shadow .15s;min-width:0}
.tabcard:hover{transform:translateY(-1px);border-color:#9AB6D6;box-shadow:0 14px 28px -22px rgba(30,58,95,.7)}
.tabcard .tc-t{font-size:15.5px;font-weight:800;letter-spacing:-.01em;display:flex;align-items:center;gap:6px}
.tabcard .tc-n{font-size:13px;font-weight:800;color:var(--forest-d)}
.tabcard .tc-d{font-size:11.5px;color:var(--muted);font-weight:600;line-height:1.5}
/* 새 탭 카드 배지·요소 */
.k-elem{background:#2563EB;color:#fff}.k-mid{background:#0F766E;color:#fff}.k-high{background:#7C3AED;color:#fff}
.k-spec{background:#B45309;color:#fff}.k-etc{background:#64748B;color:#fff}
.k-kids{background:#DB2777;color:#fff}.k-lib{background:#0369A1;color:#fff}
.k-sport{background:#15803D;color:#fff}.k-child{background:#B45309;color:#fff}.k-teen{background:#6D28D9;color:#fff}
.k-dol-c{background:#B45309;color:#fff}.k-dol-e{background:#0E7490;color:#fff}.k-dol-g{background:#BE185D;color:#fff}.k-dol-p{background:#4D7C0F;color:#fff}.k-dol-h{background:#7C3AED;color:#fff}.k-dol-t{background:#6D28D9;color:#fff}
.ic-line{font-size:12.5px;color:#334155;margin-top:3px;line-height:1.55;word-break:keep-all}
.ic-line b{font-weight:800;color:var(--forest-d)}
.ic-chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}
.ic-chip{display:inline-flex;align-items:center;gap:3px;font-size:11px;font-weight:700;border:1px solid var(--border);background:#F8FAFC;color:#475569;border-radius:999px;padding:1px 8px;line-height:1.7;white-space:nowrap}
.ic-chip.on{background:var(--forest-soft);border-color:var(--forest-line);color:var(--forest-d)}
.ic-chip.off{background:#F1F5F9;color:#94A3B8}
.ic-meter{height:5px;border-radius:99px;background:#E5ECF5;margin-top:6px;overflow:hidden}
.ic-meter i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#9AB6D6,#294E7E)}
.ic-status{display:inline-flex;align-items:center;gap:3px;font-size:11px;font-weight:800;border-radius:999px;padding:1px 8px;line-height:1.7;white-space:nowrap}
.ic-status.open{background:var(--good-bg);border:1px solid var(--good-line);color:var(--good)}
.ic-status.closed{background:#F1F5F9;border:1px solid #E2E8F0;color:#64748B}
.dlg-meal-day{border:1px solid var(--border);border-radius:12px;padding:10px 12px;margin:0 0 8px;background:#F8FAFC}
.dlg-meal-day h4{margin:0 0 4px;font-size:13px;font-weight:800;color:var(--forest-d);display:flex;gap:6px;align-items:baseline;flex-wrap:wrap}
.dlg-meal-day h4 small{font-size:11.5px;font-weight:600;color:var(--muted)}
.dlg-meal-row{font-size:12.5px;color:#334155;line-height:1.8;margin-top:3px}
.dlg-meal-row > b{color:var(--ink);font-size:12px}
.dish{display:inline-block;margin:1px 3px 1px 0;padding:0 2px;white-space:nowrap}
.al{display:inline-block;margin-left:1px;padding:0 3px;font-size:10px;font-weight:800;color:#fff;background:var(--forest);border-radius:4px;line-height:1.55;vertical-align:1px}
.sched-list{display:flex;flex-direction:column;gap:5px}
.sched-item{display:flex;gap:8px;align-items:baseline;font-size:12.5px;line-height:1.55;padding:6px 9px;border:1px solid var(--border);border-radius:9px;background:#fff}
.sched-item .sd{flex:0 0 auto;font-weight:800;color:var(--forest-d);font-variant-numeric:tabular-nums;min-width:78px}
.sched-item .sn{font-weight:700;color:var(--ink);word-break:keep-all}
.sched-item .sg{color:var(--muted);font-size:11px;font-weight:600}
.sched-item.major{border-color:var(--forest-line);background:linear-gradient(90deg,#EDF3FA,#fff)}
.sched-item .sbtr{font-size:10.5px;font-weight:800;color:#92400E;background:#FEF3C7;border-radius:4px;padding:0 5px;line-height:1.7}
.sched-item.past{opacity:.55}
.tab-cta{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 4px}
.tab-cta a{display:inline-flex;align-items:center;gap:6px;padding:9px 14px;border-radius:999px;border:1px solid var(--forest-line);background:var(--forest-soft);color:var(--forest-d);font-size:13px;font-weight:800;text-decoration:none}
.tab-cta a:hover{background:var(--forest-bg)}
/* 알레르기 번호 배지(옅게) + 툴팁 */
.al{position:relative;display:inline-block;margin-left:2px;padding:0 3px;font-size:10px;font-weight:700;color:#3A537A;background:#EDF2F9;border:1px solid #D3DFED;border-radius:4px;line-height:1.6;vertical-align:1px;cursor:help}
.al.hit{color:#B45309;background:#FEF3C7;border-color:#F5C97A;font-weight:800}
.al::after{content:attr(data-tip);position:absolute;left:50%;bottom:calc(100% + 6px);transform:translateX(-50%) scale(.96);white-space:nowrap;background:#16233B;color:#fff;font-size:11px;font-weight:700;line-height:1.5;padding:4px 8px;border-radius:7px;box-shadow:0 6px 16px -8px rgba(0,0,0,.55);opacity:0;visibility:hidden;pointer-events:none;transition:opacity .12s,transform .12s;z-index:9}
.al::before{content:"";position:absolute;left:50%;bottom:calc(100% + 1px);transform:translateX(-50%);border:5px solid transparent;border-top-color:#16233B;opacity:0;visibility:hidden;transition:opacity .12s;z-index:9}
.al:hover::after,.al:focus::after,.al.open::after{opacity:1;visibility:visible;transform:translateX(-50%) scale(1)}
.al:hover::before,.al:focus::before,.al.open::before{opacity:1;visibility:visible}
.al:focus{outline:2px solid #294E7E;outline-offset:1px}
.dish.warn{background:#FFF7E6;border-radius:4px;padding:0 3px}
.warnic{font-size:10px;margin-right:1px}
.ic-line.meal-warn{color:#92400E;background:#FFF7E6;border-radius:6px;padding:1px 5px}
.alg-box{margin-top:8px;border-top:1px dashed var(--border);padding-top:8px}
.alg-toggle{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--border);background:#FFF7F2;color:#9A3412;border-radius:999px;padding:6px 13px;font-size:12.5px;font-weight:800;cursor:pointer;line-height:1.5}
.alg-toggle[aria-expanded="true"]{border-color:#FDBA74;background:#FFEDD5}
.alg-count{font-weight:800;color:#B91C1C}
.alg-panel{margin-top:8px;background:#FFFBF7;border:1px solid #F3E3D5;border-radius:12px;padding:10px 12px}
.alg-panel[hidden]{display:none}
.alg-lead{font-size:11.5px;color:#7C5A44;font-weight:600;line-height:1.55}
.alg-chips{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0}
.alg-chip{border:1px solid var(--border);background:#fff;color:#475569;border-radius:999px;padding:3px 9px;font-size:11.5px;font-weight:700;cursor:pointer;line-height:1.7}
.alg-chip[aria-pressed="true"]{background:#FEE2E2;border-color:#FCA5A5;color:#B91C1C}
.alg-chip small{opacity:.6;margin-left:2px;font-weight:700}
.alg-actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.alg-alert{font-size:12px;font-weight:800;color:#92400E;background:#FEF3C7;border:1px solid #FDE68A;border-radius:9px;padding:7px 10px;margin-bottom:8px;line-height:1.55}
.alg-ok{font-size:12px;font-weight:800;color:#166534;background:#ECFDF5;border:1px solid #A7F3D0;border-radius:9px;padding:7px 10px;margin-bottom:8px;line-height:1.55}
/* 시험·방학·행사 D-day 배지 */
.dd-row{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}
.dd{display:inline-flex;align-items:center;gap:3px;font-size:11px;font-weight:800;border-radius:999px;padding:1px 8px;line-height:1.75;border:1px solid transparent;white-space:nowrap}
.dd.exam{background:#FEF2F2;color:#B91C1C;border-color:#FECACA}
.dd.vac,.dd.winter,.dd.summer,.dd.spring{background:#EFF6FF;color:#1D4ED8;border-color:#BFDBFE}
.dd.grad{background:#ECFDF5;color:#065F46;border-color:#A7F3D0}
.dd.event{background:#F5F3FF;color:#6D28D9;border-color:#DDD6FE}
.dd.today{box-shadow:0 0 0 2px rgba(185,28,28,.18)}
.dd.sdd{margin-left:4px;font-size:10.5px;line-height:1.6}
.dlg-dd{margin:-4px 0 8px}
/* 학교알리미 공시·학급·시간표 */
.si-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:8px;margin:6px 0 8px}
.si-card{border:1px solid var(--border);border-radius:11px;padding:9px 11px;background:#F8FAFC;min-width:0}
.si-card .si-h{font-size:11.5px;font-weight:800;color:var(--forest-d);display:flex;gap:4px;align-items:center}
.si-card .si-v{font-size:15px;font-weight:800;color:var(--ink);margin-top:2px;font-variant-numeric:tabular-nums;line-height:1.35;word-break:keep-all}
.si-card .si-d{font-size:11.5px;color:var(--muted);font-weight:600;line-height:1.55;margin-top:2px;word-break:keep-all}
.si-sub-h{font-size:12px;font-weight:800;color:var(--forest-d);margin:10px 0 4px}
.si-tbl{width:100%;border-collapse:collapse;font-size:12px;margin:6px 0 4px}
.si-tbl th,.si-tbl td{border-bottom:1px solid var(--border);padding:5px 6px;text-align:right;font-variant-numeric:tabular-nums}
.si-tbl th:first-child,.si-tbl td:first-child{text-align:left}
.si-tbl thead th{color:var(--muted);font-weight:700;font-size:11px}
.tt-grade{margin:8px 0 10px}
.tt-grade h5{margin:0 0 4px;font-size:12.5px;font-weight:800;color:var(--forest-d)}
.tt-grade h5 small{font-weight:600;color:var(--muted);font-size:11px;margin-left:4px}
.tt-grade summary{cursor:pointer;font-size:12.5px;font-weight:800;color:var(--forest-d);margin-bottom:4px;list-style-position:outside;margin-left:16px}
.tt-grade summary:hover{color:var(--forest)}
.tt-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.tt-tbl{border-collapse:collapse;width:100%;min-width:480px;font-size:11.5px}
.tt-tbl th{width:30px;text-align:left;color:var(--forest-d);font-weight:800;padding:3px 4px;vertical-align:top}
.tt-tbl td{padding:3px 4px;border-top:1px solid var(--border);vertical-align:top}
.tt-sub{display:inline-block;background:#F1F5FA;border:1px solid #DBE5F1;border-radius:6px;padding:1px 6px;margin:1px 3px 1px 0;font-weight:700;color:#334155;white-space:nowrap}
.tt-p{color:var(--muted);font-weight:700;margin-right:2px;font-size:10px}
.ic-line.si-mini{color:#334155}
/* 🚸 안전·놀이터 (어린이보호구역·CCTV) */
.k-sz-elem{background:#1D4ED8;color:#fff}.k-sz-kids{background:#DB2777;color:#fff}.k-sz-day{background:#B45309;color:#fff}.k-sz-spec{background:#7C3AED;color:#fff}.k-sz-etc{background:#64748B;color:#fff}.k-sz-play{background:#15803D;color:#fff}
.badge.sz{background:#FEF3C7;color:#92400E;border:1px solid #FDE68A}
.badge.sz.no{background:#F1F5F9;color:#64748B;border-color:#E2E8F0}
.sz-box{border:1px solid #FDE68A;background:#FFFBEB;border-radius:12px;padding:10px 12px;margin:6px 0 8px}
.sz-box .sz-h{font-size:12.5px;font-weight:800;color:#92400E;display:flex;align-items:center;gap:5px;flex-wrap:wrap;line-height:1.5}
.sz-box .sz-d{font-size:11.5px;color:#7C5A2A;font-weight:600;line-height:1.6;margin-top:3px;word-break:keep-all}
.sz-box a{color:#92400E;font-weight:800;text-decoration:underline;text-underline-offset:2px}
.toggle.sz-toggle{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:700;color:#334155}
.sztbl{width:100%;border-collapse:collapse;font-size:12.5px;margin:8px 0 14px}
.sztbl th,.sztbl td{border-bottom:1px solid var(--border);padding:6px 8px;text-align:right;font-variant-numeric:tabular-nums}
.sztbl th:first-child,.sztbl td:first-child{text-align:left}
.sztbl thead th{font-size:11.5px;color:var(--muted);font-weight:700}
.sztbl td b{color:var(--forest-d)}
.sz-note{font-size:12px;color:#7C5A2A;background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:9px 12px;line-height:1.6;margin:10px 0}
.chiprow.sz-sub{margin-top:6px;padding-top:8px;border-top:1px dashed var(--border)}
.chiprow.sz-sub[hidden]{display:none}
.chiprow.sz-sub .fbtn{font-size:12px;padding:5px 10px}
"""


# ---------------------------------------------------------------------------
# 공용 유틸
# ---------------------------------------------------------------------------
def _load(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _md(ymd: str) -> str:
    if not ymd or len(ymd) < 8:
        return ymd or ""
    return f"{int(ymd[4:6])}.{int(ymd[6:8])}"


def _dow(ymd: str) -> str:
    if not ymd or len(ymd) < 8:
        return ""
    try:
        d = date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
    except ValueError:
        return ""
    return "월화수목금토일"[d.weekday()]


def _ymd_next(ymd: str) -> str:
    return (date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8])) + timedelta(days=1)).strftime("%Y%m%d")


def _kind_group(kind: str) -> str:
    k = kind or ""
    if "특수" in k:
        return "특수학교"
    if "초등" in k or "(초)" in k:
        return "초등학교"
    if "고등" in k or "(고)" in k:
        return "고등학교"
    if "중학" in k or "(중)" in k:
        return "중학교"
    return "기타"


MAJOR_KW = ["방학", "개학", "종업", "졸업", "입학", "시업", "시험", "고사", "평가", "진학", "수능", "체육대회", "축제",
            "수학여행", "수련", "재량휴업", "휴업일", "공휴일", "개교기념", "선거", "상담주간", "설명회", "발표회",
            "경진대회", "면접", "학부모", "성탄절", "신정", "어린이날", "광복절", "삼일절", "개천절", "한글날",
            "현충일", "제헌절", "원격수업", "비수업일"]

ALLERGY_NAMES = {"1": "난류", "2": "우유", "3": "메밀", "4": "땅콩", "5": "대두", "6": "밀", "7": "고등어", "8": "게",
                 "9": "새우", "10": "돼지고기", "11": "복숭아", "12": "토마토", "13": "아황산류", "14": "호두",
                 "15": "닭고기", "16": "쇠고기", "17": "오징어", "18": "조개류", "19": "잣"}


# ---- 학사일정 압축: 방학은 이름이 달라도 한 기간 = 한 사건 ----
# NEIS 는 같은 겨울방학을 '겨울방학식'(선언일)·'겨울방학'·'동계방학'·'학년말방학' 등으로
# 조금씩 다르게, 또 주말(토요휴업일)을 빼고 주별로 끊어서 내려준다. 그대로 두면
# 상세 모달 D-day 배지에 같은 방학이 4개씩 찍히므로 핵심 방학 라벨을 한 구간으로 묶는다.
_VAC_BRACKET_RE = re.compile(r"[\(\[（【][^\)\]）】]*[\)\]）】]")
_VAC_GRADE_RE = re.compile(r"(?:\d+(?:,\d+)*(?:[~\-]\d+)?(?:학년|년)|\d+학기|전학년)")
_VAC_PREFIX = ["겨울방학", "동계방학", "여름방학", "하계방학", "학년말방학", "학기말방학", "겨울학년말",
               "학년말", "학기말", "새학년준비", "졸업후", "유치원", "초등", "중등", "고등", "종일반",
               "겨울", "동계", "여름", "하계", "봄", "및", "단기"]
_VAC_CORE = ("방학", "휴업")
_VAC_SUFFIX = ["선언식", "선언일", "개학식", "종업식", "방학식", "방학일", "시작일", "휴업일",
               "선언", "개학", "종업", "종강", "기간", "시작", "휴가", "식", "일", "중", "휴업"]
_VAC_CORE_CACHE: dict = {}


def _vac_clean(name: str) -> str:
    s = unicodedata.normalize("NFKC", name or "")
    s = _VAC_BRACKET_RE.sub("", s)
    s = s.replace(" ", "").replace("\u00a0", "").replace("·", "").replace("ㆍ", "")
    s = _VAC_GRADE_RE.sub("", s)
    return s.strip("-_/,.*")


def _vac_core(name: str) -> bool:
    """겨울방학·겨울방학식·겨울방학 선언·동계방학·동계휴업·학년말방학·봄방학처럼 '방학 자체'를
    가리키는 핵심 라벨인지. '겨울방학 프로그램'·'돌봄교실 방학' 같은 행사·프로그램명은 제외한다."""
    if name in _VAC_CORE_CACHE:
        return _VAC_CORE_CACHE[name]
    n = _vac_clean(name)
    res = False
    if n and ("방학" in n or "휴업" in n):
        if "방학" in n or any(w in n for w in ("겨울", "동계", "여름", "하계")):
            L = len(n)

            @lru_cache(None)
            def seg(i: int, stage: int) -> bool:  # stage 0·1 = 접두(계절·학년), 2 = 핵심+접미
                if i == L:
                    return stage == 2
                if stage <= 1:
                    for p in _VAC_PREFIX:
                        if n.startswith(p, i) and seg(i + len(p), 1):
                            return True
                    for c in _VAC_CORE:
                        if n.startswith(c, i) and seg(i + len(c), 2):
                            return True
                if stage == 2:
                    for sf in _VAC_SUFFIX:
                        if n.startswith(sf, i) and seg(i + len(sf), 2):
                            return True
                return False

            res = seg(0, 0)
    _VAC_CORE_CACHE[name] = res
    return res


def _vac_label(name: str, ymd: str) -> str:
    """방학 구간의 대표 이름 — 시작일 라벨을 정리해 겨울방학 / 겨울방학식 / 학년말방학 …"""
    raw = unicodedata.normalize("NFKC", name or "").replace(" ", "")
    n = _vac_clean(name)
    mm = int(ymd[4:6]) if len(ymd) >= 6 and ymd[4:6].isdigit() else 0
    if "여름" in raw or "하계" in raw:
        base = "여름방학" if mm in (6, 7, 8) else "겨울방학"  # 1월을 '여름방학'으로 잘못 적은 학교 데이터 보정
    elif "겨울" in raw or "동계" in raw:
        base = "겨울방학" if mm not in (6, 7, 8) else "여름방학"
    elif "봄" in raw:
        base = "봄방학"
    elif "학년말" in raw:
        base = "학년말방학"
    elif "학기말" in raw:
        base = "학기말방학"
    else:
        base = "여름방학" if mm in (6, 7, 8) else "겨울방학"
    return base + "식" if ("방학식" in n or "선언식" in n) else base


def _ymd_date(ymd: str) -> date:
    return date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))


def _gap_bridged(prev_end: str, nxt: str, bridge: set) -> bool:
    """prev_end 다음 날부터 nxt 전날까지가 모두 '다리 놓을 수 있는 날'(주말·공휴일 등)인지."""
    cur = _ymd_next(prev_end)
    while cur < nxt:
        if cur not in bridge:
            return False
        cur = _ymd_next(cur)
    return True


def _compress_schedule(events: list) -> list:
    """날짜별로 내려오는 학사일정을 하나의 사건 구간으로 합친다. [시작, 끝, 이름, 학년, 제외구분]

    - 방학(겨울방학·겨울방학식·겨울방학 선언·동계방학·동계휴업·학년말방학·봄방학·여름방학…)은
      이름이 조금씩 달라도 같은 방학 기간이면 주말·공휴일을 건너 하나로 묶는다(배지 중복 방지).
      이름은 시작일의 방학 라벨(예: 겨울방학·겨울방학식)을 쓰고, 학년·제외구분은 다수 기준.
    - 그 밖의 일정은 같은 이름이 연속(주말·공휴일 건너)되면 하나로 합친다.
    """
    evs = [(e[0], e[1], e[2] if len(e) > 2 else "", e[3] if len(e) > 3 else "")
           for e in events if e and len(e) >= 2 and e[1] and e[1] != "토요휴업일"]
    if not evs:
        return []
    evs.sort(key=lambda x: (x[0], x[1]))

    byday = defaultdict(list)
    for d, nm, gr, sb in evs:
        byday[d].append((nm, sb))

    vac_rows = [r for r in evs if _vac_core(r[1])]
    vac_dates = sorted({r[0] for r in vac_rows})
    vac_set = set(vac_dates)

    # 창 안의 주말
    weekend = set()
    lo, hi = _ymd_date(evs[0][0]), _ymd_date(evs[-1][0])
    cur = lo
    while cur <= hi:
        if cur.weekday() >= 5:
            weekend.add(cur.strftime("%Y%m%d"))
        cur += timedelta(days=1)
    # 방학 구간을 잇는 다리: 주말 + 방학일 + 그날 일정이 전부 공휴일·휴업일인 날(신정·설연휴 등)
    vac_bridge = set(vac_set) | weekend
    for d, rows in byday.items():
        if all(sb in ("공휴일", "휴업일") for _nm, sb in rows):
            vac_bridge.add(d)
    # 일반 일정을 잇는 다리: 주말 + 방학이 아닌 공휴일(성탄절·신정·설연휴 …)
    other_bridge = set(weekend)
    for d, rows in byday.items():
        if d not in vac_set and all(sb == "공휴일" for _nm, sb in rows):
            other_bridge.add(d)

    out = []
    # 1) 방학: 핵심 방학 라벨이 연달아(주말·공휴일 건너) 있으면 이름이 달라도 한 구간으로
    runs = []
    for d in vac_dates:
        if runs and _gap_bridged(runs[-1]["end"], d, vac_bridge):
            runs[-1]["end"] = d
        else:
            runs.append({"start": d, "end": d})
    for r in runs:
        rows = [x for x in vac_rows if r["start"] <= x[0] <= r["end"]]
        first = min(rows, key=lambda x: (x[0], x[1]))
        grs = {x[2] for x in rows}
        out.append([r["start"], r["end"], _vac_label(first[1], first[0]),
                    grs.pop() if len(grs) == 1 else "", Counter(x[3] for x in rows).most_common(1)[0][0]])

    # 2) 그 밖의 일정: 같은 이름끼리 연속(주말·공휴일 건너)이면 한 구간으로
    byname = defaultdict(list)
    for r in evs:
        if not _vac_core(r[1]):
            byname[r[1]].append(r)
    for nm, rows in byname.items():
        rows.sort(key=lambda x: x[0])
        grp = []
        for r in rows:
            if grp and _gap_bridged(grp[-1]["end"], r[0], other_bridge):
                grp[-1]["end"] = max(grp[-1]["end"], r[0])
                grp[-1]["rows"].append(r)
            else:
                grp.append({"start": r[0], "end": r[0], "rows": [r]})
        for g in grp:
            grs = {x[2] for x in g["rows"]}
            out.append([g["start"], g["end"], nm, grs.pop() if len(grs) == 1 else "",
                        Counter(x[3] for x in g["rows"]).most_common(1)[0][0]])
    out.sort(key=lambda x: (x[0], x[1], x[2]))
    return out


# ---------------------------------------------------------------------------
# 프론트 공용 JS
# ---------------------------------------------------------------------------
COMMON_JS = r"""
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined&&txt!==null)e.textContent=txt;return e;}
function ymdDisp(ymd){ if(!ymd||ymd.length<8) return ymd||''; return ymd.slice(0,4)+'.'+Number(ymd.slice(4,6))+'.'+Number(ymd.slice(6,8)); }
function mdDisp(ymd){ if(!ymd||ymd.length<8) return ymd||''; return Number(ymd.slice(4,6))+'.'+Number(ymd.slice(6,8)); }
function dowOf(ymd){ if(!ymd||ymd.length<8) return ''; var d=new Date(+ymd.slice(0,4), +ymd.slice(4,6)-1, +ymd.slice(6,8)); return '일월화수목금토'[d.getDay()]; }
function bindClear(){ document.querySelectorAll('[data-clear]').forEach(function(b){ b.addEventListener('click', function(e){ e.preventDefault(); var i=document.getElementById(b.getAttribute('data-clear')); if(i){ i.value=''; i.dispatchEvent(new Event('input',{bubbles:true})); i.focus(); } }); }); }
function skel(n){ var h=''; for(var i=0;i<n;i++) h+='<div class="skcard" aria-hidden="true"><span class="skl w30"></span><span class="skl thick w75"></span><span class="skl w60"></span><span class="skl w90"></span></div>'; return h; }
function copyText(t){ if(navigator.clipboard&&navigator.clipboard.writeText) return navigator.clipboard.writeText(t).catch(function(){}); var a=document.createElement('textarea'); a.value=t; document.body.appendChild(a); a.select(); try{document.execCommand('copy');}catch(e){} document.body.removeChild(a); return Promise.resolve(); }
function toastShow(msg){ var t=document.getElementById('aaToast'); if(!t){ t=document.createElement('div'); t.id='aaToast'; t.className='toast'; t.setAttribute('role','status'); document.body.appendChild(t); } t.textContent=msg; t.classList.add('show'); clearTimeout(window.__tt); window.__tt=setTimeout(function(){ t.classList.remove('show'); }, 1800); }
"""

# ---------------------------------------------------------------------------
# /schools/ — 학교·급식·학사
# ---------------------------------------------------------------------------
SCHOOLS_JS = COMMON_JS + r"""
(function(){
  var CFG = window.__SCHOOLS__ || {};
  var ITEMS = [], VIEW = [], shown = 0, PAGE = 30, cur = null;
  var state = { q: "", kind: "ALL", mealOnly: false, sort: "name", avoid: false };
  var $ = function(s){ return document.querySelector(s); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["schools"] || "";
  var KIND_CLS = {"초등학교":"k-elem","중학교":"k-mid","고등학교":"k-high","특수학교":"k-spec","기타":"k-etc"};
  var MEAL_NM = {"1":"조식","2":"중식","3":"석식"};
  var ALLERGY = %ALLERGY%; var MAJOR = %MAJOR%;
  var FAV_TYPE = "schools";
  var ALG_KEY = "aa_allergy_v1";
  function szBadge(z){ var t='🚸 어린이보호구역'; if(z.cy==='Y') t+=' · CCTV '+(z.cn?z.cn+'대':'설치'); else t+=' · CCTV 없음'; return t; }
  function renderSafety(it){
    var box=$('#dSafety'), title=$('#dSafetyTitle'); if(!box||!title) return;
    box.textContent=''; var z=it.sz;
    if(!z){ title.style.display='none'; box.style.display='none'; return; }
    title.style.display='flex'; box.style.display='block';
    var wrap=el('div','sz-box');
    wrap.appendChild(el('div','sz-h', szBadge(z)+'  ·  '+z.n+' ('+z.kd+')'));
    wrap.appendChild(el('div','sz-d', '관할경찰서 '+(z.pol||'미등록')+' · 보호구역 도로폭 '+(z.w?z.w+'m':'-')+' · CCTV '+(z.cy==='Y'?('설치 '+(z.cn?z.cn+'대':'대수 미상')):'미설치')+' · 좌표 '+Number(z.lat).toFixed(5)+', '+Number(z.lng).toFixed(5)));
    var d2=el('div','sz-d');
    d2.appendChild(document.createTextNode('스쿨존 주소 '+(z.a||'-')+' · 관리기관 '+(z.org||'-')+' · 기준일 '+(z.ref||'-')+' · '));
    var a=el('a','', '🚸 어린이보호구역 탭에서 보기 →'); a.href='/safety/'+(CFG.slug||'')+'.html#'+encodeURIComponent(z.i); d2.appendChild(a);
    wrap.appendChild(d2); box.appendChild(wrap);
  }
  var ALG = (function(){ try{ var o=JSON.parse(localStorage.getItem(ALG_KEY)||"{}"); return {set:Array.isArray(o.set)?o.set.map(String):[], avoid:!!o.avoid}; }catch(e){ return {set:[], avoid:false}; } })();
  state.avoid = !!ALG.avoid;
  function saveAlg(){ try{ localStorage.setItem(ALG_KEY, JSON.stringify(ALG)); }catch(e){} }
  function algHas(n){ return ALG.set.indexOf(String(n))>=0; }
  function fn(n){ return (n===null||n===undefined||isNaN(Number(n)))?'-':Number(n).toLocaleString('ko-KR'); }
  function favSnap(it){ return { k:FAV_TYPE, id:it.i, name:it.n, cat:it.k||"학교", type:it.f||"", meta:[it.c, it.y, it.o].filter(Boolean).join(" · "), addr:it.a||"", phone:it.t||"", href:location.pathname+"#"+encodeURIComponent(it.i), label:(CFG.sido||"")+" "+(CFG.sigungu||"") }; }
  function toggleFav(it){ if(window.AStore) AStore.toggleFav(favSnap(it)); }
  var listEl=$("#list"), moreEl=$("#more"), emptyEl=$("#empty"), skelEl=$("#skeleton"), countEl=$("#resultCount"), qEl=$("#q"), sortEl=$("#sort"), mealEl=$("#mealOnly"), resetEl=$("#resetBtn"), afEl=$("#activeFilters");
  function today(){ return CFG.today; }
  function todaysMeals(it){ var arr=(it.m||{})[today()]; return (arr&&arr.length)?arr:null; }
  function nextSched(it){ var s=it.s||[]; for(var i=0;i<s.length;i++){ if(s[i][1]>=today()) return s[i]; } return null; }
  function isMajor(n){ for(var i=0;i<MAJOR.length;i++) if(n.indexOf(MAJOR[i])>=0) return true; return false; }
  function hay(it){ return (it.n+" "+it.a+" "+it.k+" "+(it.k2||"")+" "+(it.o||"")+" "+(it.y||"")).toLowerCase(); }

  /* ---- 알레르기 회피 ---- */
  function dishHits(d){ var nums=(d[1]||"").split(".").filter(Boolean), hits=[]; for(var i=0;i<nums.length;i++) if(algHas(nums[i])) hits.push(nums[i]); return hits; }
  function mealHasHit(meals){ for(var i=0;i<(meals||[]).length;i++){ var ds=meals[i][2]||[]; for(var j=0;j<ds.length;j++) if(dishHits(ds[j]).length) return true; } return false; }
  function algNames(lst){ return lst.map(function(n){ return ALLERGY[n]||n; }).join("·"); }

  /* ---- 시험·방학·졸업 D-day (계절별 이모지) ---- */
  function ymdToDate(ymd){ return new Date(+ymd.slice(0,4), +ymd.slice(4,6)-1, +ymd.slice(6,8)); }
  var DD_RULES = [
    {k:"exam", ic:"📝", re:/시험|고사|평가|모의고사|수능/},
    {k:"winter", ic:"❄️", re:/겨울.*방학|동계.*방학|겨울.*휴업|동계.*휴업/},
    {k:"summer", ic:"🏖️", re:/여름.*방학|하계.*방학/},
    {k:"spring", ic:"🌸", re:/봄.*방학|학년말.*방학|학기말.*방학/},
    {k:"grad", ic:"🎓", re:/졸업식|종업식|수료식|^졸업(?:$|\()|(?:학년|\d)\s*졸업(?:$|\()|졸업\s*(?:및|,|·|\/)\s*(?:종업|졸업|수료)/},
    {k:"event", ic:"📅", re:/체육대회|운동회|축제|수학여행|현장학습|수련|발표회|경진대회|개교기념|재량휴업|휴업일|개학|입학|시업/}
  ];
  var DD_ORDER = {exam:0, winter:1, summer:2, spring:3, grad:4, event:5};
  function ddCat(name){ for(var i=0;i<DD_RULES.length;i++) if(DD_RULES[i].re.test(name||"")) return DD_RULES[i]; return null; }
  function ddInfo(ev){
    if(!ev || !ev[0] || ev[1]<today()) return null;
    var rule=ddCat(ev[2]); if(!rule) return null;
    var diff=Math.round((ymdToDate(ev[0])-ymdToDate(today()))/86400000);
    var ongoing=(ev[0]<=today() && ev[1]>=today());
    var label=ongoing ? "D-day" : ("D-"+(diff>0?diff:0));
    return {ev:ev, k:rule.k, ic:rule.ic, label:label, diff:diff, ongoing:ongoing, name:ev[2]};
  }
  /* 방학 구간이 일정 자료의 마지막 날(CFG.schedTo)까지 이어지면 끝나는 날을 알 수 없어 시작일만 보여 준다 */
  function ddOpenEnd(ev){
    if(!CFG.schedTo || !ev || !ev[1] || ev[1].length<8) return false;
    return Math.round((ymdToDate(CFG.schedTo)-ymdToDate(ev[1]))/86400000) <= 3;
  }
  function ddDateText(x){
    var a=x.ev[0], b=x.ev[1];
    if(!b || b===a) return mdDisp(a);
    if((x.k==="winter"||x.k==="summer"||x.k==="spring") && ddOpenEnd(x.ev)) return mdDisp(a);
    return mdDisp(a)+"~"+mdDisp(b);
  }
  function upcomingDD(it, max, diverse){
    var out=[], s=it.s||[];
    for(var i=0;i<s.length;i++){ var d=ddInfo(s[i]); if(d && d.diff<=45) out.push(d); }
    out.sort(function(a,b){ if(a.diff!==b.diff) return a.diff-b.diff; if(a.ev[0]!==b.ev[0]) return a.ev[0]<b.ev[0]?-1:1; return DD_ORDER[a.k]-DD_ORDER[b.k]; });
    // 같은 날 졸업식·종업식이 겹치면 '졸업·종업식' 하나로
    var merged=[], gday={};
    for(var g=0;g<out.length;g++){
      var x=out[g];
      if(x.k==="grad" && x.ev[0]===x.ev[1] && /졸업|종업/.test(x.name)){
        var o=gday[x.ev[0]];
        if(o){ if(o.name!==x.name) o.name="졸업·종업식"; continue; }
        gday[x.ev[0]]=x;
      }
      merged.push(x);
    }
    // 같은 종류(카테고리)는 배지 1개만 — 방학(겨울/여름/봄)·졸업은 이름이 달라도 하나로
    var seen={}, res=[], rest=[], cats={};
    for(var j=0;j<merged.length;j++){ var y=merged[j]; var key=y.k+"|"+y.name+"|"+y.ev[0]+"|"+y.ev[1]; if(seen[key]) continue; seen[key]=1;
      if(diverse){ if(cats[y.k]){ if(y.k==="exam"||y.k==="event") rest.push(y); continue; } cats[y.k]=1; }
      res.push(y); }
    if(diverse && max && res.length<max) res=res.concat(rest);
    res.sort(function(a,b){ if(a.diff!==b.diff) return a.diff-b.diff; return DD_ORDER[a.k]-DD_ORDER[b.k]; });
    return max ? res.slice(0,max) : res;
  }

  function match(it){
    if(state.kind!=="ALL" && it.k!==state.kind) return false;
    if(state.mealOnly && !todaysMeals(it)) return false;
    if(state.avoid && ALG.set.length){ var tm=todaysMeals(it); if(tm && mealHasHit(tm)) return false; }
    if(state.q){ var ks=state.q.toLowerCase().split(/\s+/).filter(Boolean); var h=it._hay; for(var i=0;i<ks.length;i++) if(h.indexOf(ks[i])<0) return false; }
    return true;
  }
  function sortList(arr){
    var s=state.sort;
    return arr.sort(function(x,y){
      if(s==="meal"){ var a=todaysMeals(x)?0:1,b=todaysMeals(y)?0:1; if(a!==b) return a-b; }
      if(s==="sched"){ var c=(y.s||[]).length-(x.s||[]).length; if(c) return c; }
      if(s==="students"){ var sx=(x.si&&x.si.st&&x.si.st[0])||0, sy=(y.si&&y.si.st&&y.si.st[0])||0; if(sy!==sx) return sy-sx; }
      return x.n.localeCompare(y.n,'ko');
    });
  }
  function card(it){
    var art=el('article','ac-card'); art.setAttribute('data-id', it.i);
    var main=el('button','ac-main'); main.type='button'; main.setAttribute('aria-label', it.n+' 상세 보기');
    var top=el('div','ac-top'), bd=el('div','ac-badges');
    bd.appendChild(el('span','badge '+(KIND_CLS[it.k]||'k-etc'), it.k));
    if(it.sz) bd.appendChild(el('span','badge sz'+(it.sz.cy==='Y'?'':' no'), szBadge(it.sz)));
    var tm=todaysMeals(it), ns=nextSched(it);
    var right=el('span','ac-price'+(tm?'':' unknown'), tm ? ('🍱 '+(tm[0][1]?Math.round(Number(tm[0][1]))+' kcal':MEAL_NM[tm[0][0]])) : (ns?('📅 '+mdDisp(ns[0])):''));
    top.appendChild(bd); top.appendChild(right); main.appendChild(top);
    main.appendChild(el('div','ac-name', it.n));
    var meta=[]; if(it.f) meta.push(it.f); if(it.c) meta.push(it.c); if(it.o) meta.push(it.o);
    if(it.cls && it.cls.n) meta.push(it.cls.n+'학급');
    main.appendChild(el('div','ac-meta', meta.join(' · ')||it.a));
    main.appendChild(el('div','ac-addr', it.a||''));
    if(tm){
      var ds=tm[0][2]||[], parts=[], hit=false, lim=Math.min(6, ds.length);
      for(var i=0;i<lim;i++){ var hh=(ALG.set.length?dishHits(ds[i]):[]); if(hh.length) hit=true; parts.push((hh.length?'⚠️':'')+ds[i][0]); }
      main.appendChild(el('div','ic-line'+(hit?' meal-warn':''), '오늘 '+MEAL_NM[tm[0][0]]+' · '+parts.join(' · ')+(ds.length>lim?' 외 '+(ds.length-lim)+'가지':'')));
    }
    if(ns){ main.appendChild(el('div','ic-line', '📅 '+mdDisp(ns[0])+(ns[1]!==ns[0]?'~'+mdDisp(ns[1]):'')+' · '+ns[2])); }
    var dds=upcomingDD(it,1,true);
    if(dds.length){ var dr=el('div','dd-row'); dds.forEach(function(x){ dr.appendChild(el('span','dd '+x.k+(x.ongoing?' today':''), x.ic+' '+(x.name||x.ev[2])+' '+x.label)); }); main.appendChild(dr); }
    main.addEventListener('click', function(){ openDetail(it); });
    art.appendChild(main);
    var acts=el('div','ac-acts');
    var favB=el('button','act-btn fav'); favB.type='button'; favB.setAttribute('data-fav-toggle', it.i); favB.setAttribute('data-fav-type', FAV_TYPE); favB.setAttribute('aria-pressed','false'); favB.textContent='☆ 찜';
    favB.addEventListener('click', function(e){ e.stopPropagation(); toggleFav(it); });
    var go=el('button','act-btn go','상세 →'); go.type='button';
    go.addEventListener('click', function(){ openDetail(it); });
    acts.appendChild(favB); acts.appendChild(go); art.appendChild(acts);
    return art;
  }
  function render(reset){
    if(reset){ listEl.textContent=''; shown=0; }
    var frag=document.createDocumentFragment(), end=Math.min(shown+PAGE, VIEW.length);
    for(var i=shown;i<end;i++) frag.appendChild(card(VIEW[i]));
    listEl.appendChild(frag); shown=end;
    if(window.AStore) AStore.syncFavButtons(listEl);
    if(shown<VIEW.length){ moreEl.style.display='block'; moreEl.textContent='더 보기 ('+(VIEW.length-shown).toLocaleString('ko-KR')+'곳 남음)'; } else moreEl.style.display='none';
    if(!VIEW.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display = VIEW.length?'none':'flex';
  }
  function chipStates(){
    document.querySelectorAll('.fbtn').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-kind')===state.kind); });
    mealEl.checked=state.mealOnly; if(sortEl.value!==state.sort) sortEl.value=state.sort;
    resetEl.hidden = !(state.q||state.kind!=='ALL'||state.mealOnly||state.avoid);
  }
  function syncUrl(){
    var p=new URLSearchParams();
    if(state.q) p.set('q', state.q); if(state.kind!=='ALL') p.set('kind', state.kind);
    if(state.mealOnly) p.set('mealOnly','1'); if(state.sort!=='name') p.set('sort', state.sort);
    if(state.avoid && ALG.set.length) p.set('avoid','1');
    var qs=p.toString(); try{ history.replaceState(null,'', location.pathname+(qs?'?'+qs:'')+(location.hash||'')); }catch(e){}
  }
  function apply(reset){
    VIEW=sortList(ITEMS.filter(match)); if(reset!==false) render(true);
    countEl.textContent=VIEW.length.toLocaleString('ko-KR'); chipStates(); syncUrl();
    if(afEl){
      var algTxt = (ALG.set.length ? ' · ⚠️ 내 아이 알레르기: '+algNames(ALG.set)+(state.avoid?' (해당 학교 숨김)':'') : '');
      afEl.textContent=((state.q||state.kind!=='ALL'||state.mealOnly)?('전체 '+ITEMS.length.toLocaleString('ko-KR')+'곳 중 '+VIEW.length.toLocaleString('ko-KR')+'곳 표시'):'급식 식단은 나이스(NEIS) 등록 기준 · 이번 주(최근~예정) 기준')+algTxt;
    }
  }
  function loadFromUrl(){
    var p=new URLSearchParams(location.search);
    if(p.get('q')){ state.q=p.get('q'); qEl.value=state.q; }
    if(p.get('kind')) state.kind=p.get('kind');
    if(p.get('mealOnly')==='1') state.mealOnly=true;
    if(p.get('sort')) state.sort=p.get('sort');
    if(p.get('avoid')==='1' && ALG.set.length){ state.avoid=true; ALG.avoid=true; }
  }
  function dishNodes(box, dishes){
    (dishes||[]).forEach(function(d){
      var hits=(ALG.set.length?dishHits(d):[]);
      var sp=el('span','dish'+(hits.length?' warn':''));
      if(hits.length) sp.appendChild(el('span','warnic','⚠️'));
      sp.appendChild(document.createTextNode(d[0]));
      if(d[1]){ d[1].split('.').filter(Boolean).forEach(function(n){ var a=el('span','al'+(algHas(n)?' hit':''), n); a.setAttribute('data-tip',(ALLERGY[n]||n)+' 알레르기'); a.setAttribute('tabindex','0'); a.setAttribute('role','note'); a.setAttribute('aria-label',(ALLERGY[n]||n)+' 알레르기 유발물질'+(algHas(n)?' · 우리 아이 해당':'')); sp.appendChild(a); }); }
      box.appendChild(sp);
    });
  }
  function statCard(icon, title, value, desc){
    var c=el('div','si-card');
    c.appendChild(el('div','si-h', icon+' '+title));
    if(value!==undefined && value!==null && value!=='') c.appendChild(el('div','si-v', String(value)));
    if(desc) c.appendChild(el('div','si-d', desc));
    return c;
  }
  function renderDday(it){
    var box=$('#dDday'); if(!box) return; box.textContent='';
    var dds=upcomingDD(it,4,true);
    if(!dds.length){ box.style.display='none'; return; }
    box.style.display='flex';
    dds.forEach(function(x){
      var b=el('span','dd '+x.k+(x.ongoing?' today':''));
      b.textContent=x.ic+' '+(x.name||x.ev[2]||'')+' · '+ddDateText(x)+' '+x.label;
      box.appendChild(b);
    });
  }
  function renderClass(it){
    var box=$('#dClass'), title=$('#dClassTitle'); if(!box||!title) return;
    box.textContent=''; box.style.display='block'; title.style.display='flex';
    var si=it.si||{}, cls=it.cls||null, mj=it.mj||null, st=si.st||null, has=false;
    var grid=el('div','si-grid');
    if(st){
      has=true;
      grid.appendChild(statCard('👥','학생 수', fn(st[0])+'명', '학급 '+fn(st[1])+' · 학급당 '+(st[2]!=null?st[2]+'명':'-')));
      if(si.gn){
        var gtxt = (si.gn[0] && si.gn[1]) ? (fn(si.gn[0])+' · '+fn(si.gn[1])) : (si.gn[0] ? ('남 '+fn(si.gn[0])+'명') : ('여 '+fn(si.gn[1])+'명'));
        grid.appendChild(statCard('🚻','남 · 여학생', gtxt, '남 '+fn(si.gn[0])+'명 · 여 '+fn(si.gn[1])+'명'));
      }
      grid.appendChild(statCard('🧑‍🏫','교원', (si.tc?fn(si.tc.t):fn(st[3]))+'명', (si.tc?('남 '+fn(si.tc.m)+' · 여 '+fn(si.tc.w)+' · '):'')+'수업교원 1인당 학생 '+(st[4]!=null?st[4]+'명':'-')));
    } else if(si.gn){
      has=true; grid.appendChild(statCard('🚻','남 · 여학생', fn(si.gn[0])+' · '+fn(si.gn[1]), '학교알리미 공시'));
    }
    if(cls && cls.n){
      has=true;
      var gs=Object.keys(cls.g||{}).map(function(g){ return g+'학년 '+cls.g[g]+'반'; }).join(' · ');
      grid.appendChild(statCard('🏫','학급 편성', cls.n+'학급', gs+(cls.ay?' ('+cls.ay+'학년도)':'')));
    }
    if(grid.children.length) box.appendChild(grid);
    if(si.sg){
      var tb=el('table','si-tbl');
      var thead=document.createElement('thead'); var trh=document.createElement('tr');
      ['학년','학생 수','학급 수','학급당 학생 수'].forEach(function(h){ trh.appendChild(el('th','',h)); });
      thead.appendChild(trh); tb.appendChild(thead);
      var tbody=document.createElement('tbody');
      Object.keys(si.sg).sort(function(a,b){return a-b;}).forEach(function(g){
        var row=si.sg[g]; var tr=document.createElement('tr');
        tr.appendChild(el('td','', g+'학년'));
        tr.appendChild(el('td','', row[0]!=null?fn(row[0])+'명':'-'));
        tr.appendChild(el('td','', row[1]!=null?fn(row[1])+'학급':'-'));
        tr.appendChild(el('td','', row[2]!=null?row[2]+'명':'-'));
        tbody.appendChild(tr);
      });
      if(si.sp && (si.sp[0]||si.sp[1])){
        var tr2=document.createElement('tr');
        tr2.appendChild(el('td','','특수학급')); tr2.appendChild(el('td','', fn(si.sp[1])+'명')); tr2.appendChild(el('td','', fn(si.sp[0])+'학급')); tr2.appendChild(el('td','','-'));
        tbody.appendChild(tr2);
      }
      tb.appendChild(tbody); box.appendChild(tb);
    } else if(cls && cls.n && !si.st){
      var tb2=el('table','si-tbl'); var tbody2=document.createElement('tbody');
      Object.keys(cls.g||{}).forEach(function(g){
        var tr=document.createElement('tr'); tr.appendChild(el('td','',g+'학년')); tr.appendChild(el('td','',cls.g[g]+'학급')); tbody2.appendChild(tr);
      });
      tb2.appendChild(tbody2); box.appendChild(tb2);
    }
    if(mj && mj.length){
      has=true;
      box.appendChild(el('div','si-sub-h','🎓 계열 · 학과 ('+mj.length+')'));
      var mc=el('div','ic-chips');
      mj.forEach(function(p){ mc.appendChild(el('span','ic-chip', [p[0],p[1]].filter(Boolean).join(' · ') || '-')); });
      box.appendChild(mc);
    }
    if(si.tc && si.tc.by && si.tc.by.length){
      has=true;
      box.appendChild(el('div','si-sub-h','🧑‍🏫 교원 구성 ('+si.tc.t+'명)'));
      var tc=el('div','ic-chips');
      si.tc.by.forEach(function(p){ tc.appendChild(el('span','ic-chip', p[0]+' '+p[1]+'명')); });
      box.appendChild(tc);
    }
    if(!has){ title.style.display='none'; box.style.display='none'; }
  }
  function renderTT(it){
    var box=$('#dTT'), title=$('#dTTTitle'); if(!box||!title) return;
    box.textContent='';
    var tt=it.tt; if(!tt || !tt.g || !Object.keys(tt.g).length){ title.style.display='none'; box.style.display='none'; return; }
    title.style.display='flex'; box.style.display='block';
    box.appendChild(el('div','dlg-note','이번 주 요일별 대표 시간표'+(CFG.ttFrom?' · '+ymdDisp(CFG.ttFrom)+'~'+ymdDisp(CFG.ttTo):'')+' · 학년별 대표 학급 기준(나이스 등록) · 실제 수업과 다를 수 있습니다.'));
    var gkeys=Object.keys(tt.g);
    gkeys.forEach(function(g, gi){
      var gd=tt.g[g]; if(!gd || !gd.d) return;
      var fold = gkeys.length>3 && gi>=2;
      var wrap=document.createElement(fold?'details':'div');
      wrap.className='tt-grade';
      if(fold){
        var sm=document.createElement('summary');
        sm.textContent=(isNaN(+g)?g:g+'학년')+' · 대표 학급 '+gd.c+'반 · '+Object.keys(gd.d).join('·')+' 수업';
        wrap.appendChild(sm);
      } else {
        var h=document.createElement('h5');
        h.appendChild(document.createTextNode((isNaN(+g)?g:g+'학년')+' '));
        h.appendChild(el('small','','대표 학급 '+gd.c+'반'));
        wrap.appendChild(h);
      }
      var sc=el('div','tt-scroll');
      var tb=el('table','tt-tbl'); var tbody=document.createElement('tbody');
      ['월','화','수','목','금'].forEach(function(day){
        var arr=gd.d[day]; if(!arr || !arr.length) return;
        var tr=document.createElement('tr');
        tr.appendChild(el('th','', day));
        var td=el('td');
        arr.forEach(function(s, i){ var sp=el('span','tt-sub'); sp.appendChild(el('span','tt-p', String(i+1))); sp.appendChild(document.createTextNode(s)); td.appendChild(sp); });
        tr.appendChild(td); tbody.appendChild(tr);
      });
      tb.appendChild(tbody); sc.appendChild(tb); wrap.appendChild(sc); box.appendChild(wrap);
    });
  }
  function renderSI(it){
    var box=$('#dSI'), title=$('#dSITitle'); if(!box||!title) return;
    box.textContent='';
    var si=it.si||{}, grid=el('div','si-grid'), n=0;
    if(si.cl && (si.cl[0]||si.cl[1]||si.cl[3]||si.cl[4])){
      n++;
      var cd=[]; if(si.cl[1]||si.cl[2]) cd.push('창의적체험동아리 '+fn(si.cl[0])+'개 (참여 '+fn(si.cl[1])+'명'+(si.cl[2]?' · 지도교사 '+fn(si.cl[2])+'명':'')+')');
      if(si.cl[3]||si.cl[4]) cd.push('학생자율동아리 '+fn(si.cl[3])+'개 (참여 '+fn(si.cl[4])+'명'+(si.cl[5]?' · 지도교사 '+fn(si.cl[5])+'명':'')+')');
      grid.appendChild(statCard('🎭','동아리 활동', fn((si.cl[0]||0)+(si.cl[3]||0))+'개', cd.join(' / ')));
    }
    if(si.af && (si.af[0]||si.af[1]||si.af[2]||si.af[7]||si.af[9])){
      n++;
      var ad=[]; if(si.af[0]||si.af[1]) ad.push('프로그램 '+fn(si.af[0])+'개 · 수강 '+fn(si.af[1])+'명'+(si.af[2]?' · 참여학생 '+fn(si.af[2])+'명':''));
      var d3=[]; if(si.af[3]) d3.push('교과 '+si.af[3]+'개/'+fn(si.af[4])+'명'); if(si.af[5]) d3.push('특기적성 '+si.af[5]+'개/'+fn(si.af[6])+'명');
      if(d3.length) ad.push(d3.join(', '));
      if(si.af[7]||si.af[9]) ad.push('초등돌봄교실 오후 '+si.af[7]+'실/'+fn(si.af[8])+'명'+(si.af[9]?' · 저녁 '+si.af[9]+'실/'+fn(si.af[10])+'명':''));
      grid.appendChild(statCard('🌇','방과후학교', fn(si.af[0])+'개 프로그램', ad.join(' · ')));
    }
    if(si.ml && (si.ml.op||si.ml.n!=null)){
      n++;
      var m=si.ml;
      grid.appendChild(statCard('🍱','급식 운영', (m.op||'-')+(m.r!=null?' · 급식률 '+m.r+'%':''), '급식학생 '+fn(m.n)+'명 / 전체 '+fn(m.tot)+'명 · 영양사 '+m.nt+' · 조리사 '+m.ck+' · 조리원 '+m.ca+(m.pl?' · 배식 '+m.pl:'')));
    }
    if(si.ls && (si.ls.d||si.ls.w)){
      n++;
      var l=si.ls;
      grid.appendChild(statCard('📖','수업일수·수업시수', (l.d? l.d+'일':'')+(l.w?' · 주당 '+fn(l.w)+'시간':''), '수업교원 '+fn(l.tc)+'명'+(l.per!=null?' · 교사 1인당 주당 '+l.per+'시간':'')));
    }
    if(!n){ title.style.display='none'; box.style.display='none'; return; }
    title.style.display='flex'; box.style.display='block';
    box.appendChild(grid);
    box.appendChild(el('div','dlg-note','* 학교알리미(한국교육학술정보원)'+(CFG.siYear?' '+CFG.siYear+'년':'')+' 정보공시 기준 · 공시 시점에 따라 다를 수 있습니다.'));
  }
  function openDetail(it){
    cur=it; var dlg=$('#detail');
    $('#dName').textContent=it.n;
    var b=$('#dBadges'); b.textContent='';
    b.appendChild(el('span','badge '+(KIND_CLS[it.k]||'k-etc'), it.k));
    if(it.f) b.appendChild(el('span','badge ghost', it.f));
    if(it.c) b.appendChild(el('span','badge ghost', it.c));
    if(it.y) b.appendChild(el('span','badge ghost', it.y));
    if(it.dn) b.appendChild(el('span','badge ghost', it.dn));
    if(it.sz) b.appendChild(el('span','badge sz'+(it.sz.cy==='Y'?'':' no'), szBadge(it.sz)));
    renderSafety(it);
    renderDday(it);
    var info=$('#dInfo'); info.textContent='';
    var rows=[['주소', it.a||'-'],['전화', it.t||'미등록'],['홈페이지', it.h||'-'],['설립구분', it.f||'-'],['남녀공학', it.c||'-'],['고교유형', it.y||'-'],['주·야간', it.dn||'-'],['관할 교육지원청', it.o||'-'],['개교기념일', it.an?ymdDisp(it.an):'-'],['설립일', it.ed?ymdDisp(it.ed):'-'],['학교코드', it.i]];
    rows.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',r[1])); info.appendChild(tr); });
    var home=$('#dHome'); if(it.h){ home.style.display='inline-flex'; home.href=it.h; } else home.style.display='none';
    var tel=$('#dTel'); if(it.t){ tel.style.display='inline-flex'; tel.href='tel:'+it.t.replace(/[^\d+]/g,''); tel.textContent='📞 '+it.t; } else tel.style.display='none';
    var qq=encodeURIComponent((it.n+' '+(it.a||'')).trim());
    $('#dMapN').href='https://map.naver.com/p/search/'+qq; $('#dMapK').href='https://map.kakao.com/link/search/'+qq;
    var m=it.m||{}, dates=Object.keys(m).sort(), mw=$('#dMeals'), mt=$('#dMealTitle'), mn=$('#dMealNote');
    mw.textContent='';
    if(dates.length){
      mt.style.display='flex'; mw.style.display='block'; if(mn) mn.style.display='block';
      if(ALG.set.length){
        var allHits={};
        dates.forEach(function(d){ m[d].forEach(function(mm){ (mm[2]||[]).forEach(function(dd){ dishHits(dd).forEach(function(n){ allHits[n]=1; }); }); }); });
        var hk=Object.keys(allHits), alAlert=el('div', hk.length?'alg-alert':'alg-ok');
        alAlert.textContent = hk.length ? ('⚠️ 우리 아이 알레르기('+algNames(hk)+')가 든 메뉴가 이번 주 식단에 있습니다. ⚠️ 표시된 메뉴를 확인하세요.') : ('✅ 이번 주 식단에는 우리 아이 알레르기('+algNames(ALG.set)+')가 든 메뉴가 없습니다.');
        mw.appendChild(alAlert);
      }
      dates.forEach(function(d){
        var box=el('div','dlg-meal-day'), h=el('h4');
        h.appendChild(el('span','', ymdDisp(d)+' ('+dowOf(d)+')'+(d===today()?' · 오늘':''))); box.appendChild(h);
        m[d].forEach(function(mm){ var row=el('div','dlg-meal-row'); row.appendChild(el('b','', (MEAL_NM[mm[0]]||mm[0])+(mm[1]?' '+Math.round(Number(mm[1]))+'kcal':'')+' · ')); dishNodes(row, mm[2]); box.appendChild(row); });
        mw.appendChild(box);
      });
    } else { mt.style.display='none'; mw.style.display='none'; if(mn) mn.style.display='none'; }
    var s=it.s||[], sw=$('#dSched'), st=$('#dSchedTitle'); sw.textContent='';
    if(s.length){
      st.style.display='flex'; sw.style.display='flex';
      s.forEach(function(ev){
        var di=ddInfo(ev);
        var div=el('div','sched-item'+(isMajor(ev[2])?' major':'')+(ev[1]<today()?' past':''));
        div.appendChild(el('span','sd', mdDisp(ev[0])+(ev[1]!==ev[0]?'~'+mdDisp(ev[1]):'')+' ('+dowOf(ev[0])+')'));
        var body=el('span','sn', ev[2]);
        if(ev[3]) body.appendChild(el('span','sg',' '+ev[3]+'학년'));
        if(ev[4]) body.appendChild(el('span','sbtr',' '+ev[4]));
        if(di) body.appendChild(el('span','dd '+di.k+' sdd', di.ic+' '+di.label));
        div.appendChild(body); sw.appendChild(div);
      });
    } else { st.style.display='none'; sw.style.display='none'; }
    renderClass(it); renderTT(it); renderSI(it);
    var dfav=$('#dFav'); if(dfav){ dfav.setAttribute('data-fav-toggle', it.i); dfav.setAttribute('data-fav-type', FAV_TYPE); dfav.setAttribute('data-fav-off','☆ 찜하기'); if(window.AStore) AStore.syncFavButtons(dlg); }
    if(dlg.showModal){ if(!dlg.open) dlg.showModal(); } else dlg.setAttribute('open','');
    try{ history.replaceState(null,'', location.pathname+location.search+'#'+encodeURIComponent(it.i)); }catch(e){}
  }
  function closeDetail(){ var dlg=$('#detail'); if(dlg.open) dlg.close(); try{ history.replaceState(null,'', location.pathname+location.search); }catch(e){} }
  function openByHash(){ var h=decodeURIComponent((location.hash||'').slice(1)); if(!h) return false; for(var i=0;i<ITEMS.length;i++){ if(String(ITEMS[i].i)===h){ openDetail(ITEMS[i]); return true; } } return false; }
  window.AOpenDetailById=function(id){ for(var i=0;i<ITEMS.length;i++){ if(String(ITEMS[i].i)===String(id)){ openDetail(ITEMS[i]); return true; } } return false; };
  function syncAlg(){
    document.querySelectorAll('.alg-chip').forEach(function(b){ b.setAttribute('aria-pressed', algHas(b.getAttribute('data-alg'))?'true':'false'); });
    var cnt=$('#algCount'); if(cnt) cnt.textContent = ALG.set.length ? algNames(ALG.set.slice().sort(function(a,b){return a-b;})) : '';
    var av=$('#algAvoid'); if(av) av.checked=!!ALG.avoid;
  }
  function buildAlgChips(){
    var box=$('#algChips'); if(!box) return;
    box.textContent='';
    Object.keys(ALLERGY).sort(function(a,b){return a-b;}).forEach(function(n){
      var b=el('button','alg-chip'); b.type='button'; b.setAttribute('data-alg', n); b.setAttribute('aria-pressed','false');
      b.appendChild(document.createTextNode(ALLERGY[n])); b.appendChild(el('small','', n));
      b.addEventListener('click', function(){ var i=ALG.set.indexOf(n); if(i>=0) ALG.set.splice(i,1); else ALG.set.push(n); saveAlg(); syncAlg(); apply(); });
      box.appendChild(b);
    });
  }
  function wire(){
    qEl.addEventListener('input', function(){ state.q=qEl.value.trim(); apply(); });
    sortEl.addEventListener('change', function(){ state.sort=sortEl.value; apply(); });
    mealEl.addEventListener('change', function(){ state.mealOnly=mealEl.checked; apply(); });
    document.querySelectorAll('.fbtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.kind=btn.getAttribute('data-kind'); apply(); }); });
    resetEl.addEventListener('click', function(){ state.q=''; state.kind='ALL'; state.mealOnly=false; state.avoid=false; ALG.avoid=false; saveAlg(); syncAlg(); state.sort='name'; qEl.value=''; apply(); });
    moreEl.addEventListener('click', function(){ render(false); });
    $('#dClose').addEventListener('click', closeDetail);
    $('#dFav').addEventListener('click', function(){ if(cur) toggleFav(cur); });
    var dlg=$('#detail'); dlg.addEventListener('click', function(e){ if(e.target===dlg) closeDetail(); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&dlg.open) closeDetail(); });
    window.addEventListener('hashchange', openByHash);
    $('#dShare').addEventListener('click', function(){ if(!cur) return; var url=location.origin+location.pathname+'#'+encodeURIComponent(cur.i);
      if(/Mobi|Android|iPhone|iPad/i.test(navigator.userAgent||'') && navigator.share){ navigator.share({title: cur.n, url: url}).catch(function(){ copyText(url); toastShow('링크를 복사했어요'); }); } else { copyText(url); toastShow('링크를 복사했어요'); } });
    var at=$('#algToggle'), ap=$('#algPanel');
    if(at&&ap){ at.addEventListener('click', function(){ var opening=ap.hidden; ap.hidden=!opening; at.setAttribute('aria-expanded', opening?'true':'false'); }); if(ALG.set.length||ALG.avoid){ ap.hidden=false; at.setAttribute('aria-expanded','true'); } }
    var av=$('#algAvoid'); if(av) av.addEventListener('change', function(){ ALG.avoid=av.checked; state.avoid=av.checked; saveAlg(); apply(); });
    var ac=$('#algClear'); if(ac) ac.addEventListener('click', function(){ ALG.set=[]; ALG.avoid=false; state.avoid=false; saveAlg(); syncAlg(); apply(); });
    document.addEventListener('click', function(e){ var t=e.target; if(t && t.classList && t.classList.contains('al')){ document.querySelectorAll('.al.open').forEach(function(x){ if(x!==t) x.classList.remove('open'); }); t.classList.toggle('open'); } });
    bindClear();
  }
  function init(){
    buildAlgChips(); syncAlg();
    wire();
    fetch('/data/schools/'+encodeURIComponent(CFG.slug)+'.json').then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
      .then(function(d){ ITEMS=d.items||[]; ITEMS.forEach(function(it){ it._hay=hay(it); }); if(skelEl) skelEl.style.display='none'; loadFromUrl(); syncAlg(); apply(); openByHash(); })
      .catch(function(err){ if(skelEl) skelEl.style.display='none'; var le=$('#loading'); if(le){ le.style.display='block'; le.textContent='학교 목록을 불러오지 못했습니다. ('+err.message+')'; } });
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def _meals_pack(rows: list) -> dict:
    """[날짜, 식사코드, kcal, 요리목록] 리스트 → {날짜: [[코드, kcal, 요리], ...]}"""
    out = {}
    for m in rows or []:
        if not m or len(m) < 4:
            continue
        out.setdefault(m[0], []).append([m[1], m[2], m[3]])
    for k in out:
        out[k].sort(key=lambda x: str(x[0]))
    return out


def _fmt_ju_org(v: str) -> str:
    """NEIS 관할 교육지원청 문자열에 시·도명 뒤 공백이 빠져 있다('전남광주통합특별시광주동부교육지원청') → 읽기 쉽게 띄어 쓴다."""
    t = (v or "").strip()
    if not t:
        return ""
    return re.sub(
        r"^(서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원특별자치도|충청북도|충청남도|전북특별자치도|전라남도|경상북도|경상남도|제주특별자치도|전남광주통합특별시)(?=\S)",
        r"\1 ", t)


def _school_pack(it: dict, meals: list, sched: list, cls_info: dict | None = None, major: list | None = None,
                 tt: dict | None = None, si: dict | None = None) -> dict:
    rec = {"i": it["id"], "n": it["name"], "k": _kind_group(it.get("kind", "")), "k2": it.get("kind", ""),
           "f": it.get("fond", ""), "c": it.get("coedu", ""), "a": it.get("addr", ""), "t": it.get("tel", ""),
           "h": it.get("homepage", ""), "y": it.get("hs_type", ""), "dn": it.get("day_night", ""),
           "o": _fmt_ju_org(it.get("ju_org", "")), "z": it.get("zip", ""), "an": it.get("anniv", ""), "ed": it.get("fond_ymd", "")}
    mp = _meals_pack(meals)
    if mp:
        rec["m"] = mp
    if sched:
        rec["s"] = sched
    # NEIS 학급 편성(classInfo) — {"ay": "2026", "g": {"1": 5, …}, "n": 19}
    if cls_info and cls_info.get("n"):
        rec["cls"] = cls_info
    # NEIS 학과정보(schoolMajorinfo) — [[계열, 학과·과정], …]
    if major:
        rec["mj"] = major
    # NEIS 이번 주 시간표 — {"f": "20261221", "t": "20261225", "g": {"1": {"c": "1", "d": {"월": [과목…]}}}}
    if tt and tt.get("g"):
        rec["tt"] = tt
    # 학교알리미 공시정보 — 학생·학급·교원·동아리·방과후·급식·수업
    if si:
        rec["si"] = si
    return rec


def _regions_related(slug, sido, ordered_slugs, stats_dict, basepath, fn_count, coords):
    near = []
    c = coords[slug]
    for s in ordered_slugs:
        if s == slug:
            continue
        cc = coords[s]
        near.append((base.haversine(c["lat"], c["lng"], cc["lat"], cc["lng"]), s))
    near.sort(key=lambda x: x[0])
    near_html = ('<div class="sub-h">📍 가까운 시·군·구</div><div class="region-grid">' + "".join(
        f'<a href="{basepath}{s}.html">{E(s.split("-", 1)[1])} <small>{fn_count(stats_dict[s])} · {d:.1f}km</small></a>' for d, s in near[:5]) + '</div>')
    sib = [(s, stats_dict[s]) for s in ordered_slugs if s.startswith(sido + "-") and s != slug and s in stats_dict and stats_dict[s].get("count")]
    sib.sort(key=lambda x: (-x[1]["count"], x[0]))
    sib_html = ""
    if sib:
        sib_html = (f'<div class="sub-h">{E(sido)} 다른 지역 보기</div><div class="region-grid">' + "".join(
            f'<a href="{basepath}{s}.html">{E(s.split("-", 1)[1])} <small>{fn_count(d)}</small></a>' for s, d in sib[:12]) + '</div>')
    return f'<section class="related card">{near_html}{sib_html}</section>'


# ---------------------------------------------------------------------------
# 🚸 어린이보호구역(스쿨존) 매칭 헬퍼 — 학교·유치원 카드/상세에 안전 배지 연결
# ---------------------------------------------------------------------------
SAFETY_PREF = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원",
               "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
SZT_KIND_CLS = {"초등학교": "k-sz-elem", "유치원": "k-sz-kids", "어린이집": "k-sz-day", "특수학교": "k-sz-spec"}
SAFETY_EXTRA = ROOT / "data" / "safety_extra.json"


def _znorm(name: str) -> str:
    """학교명·스쿨존 대상시설명 비교용 — 공백·기호 제거 + '서울' 등 시도 접두어 제거."""
    s = re.sub(r"[\s\(\)\[\]·,\-\.]", "", name or "").lower()
    for p in SAFETY_PREF:
        if s.startswith(p) and len(s) > len(p) + 3:
            return s[len(p):]
    return s


def _safety_zones_by_slug() -> dict:
    doc = _load(SAFETY_EXTRA, {}) or {}
    out = defaultdict(list)
    for z in doc.get("zones", []) or []:
        out[z["slug"]].append(z)
    return out


def _zone_pack(z: dict, d=None, m: str = "") -> dict:
    rec = {"i": z["i"], "n": z["n"], "kd": z["kd"], "cy": z["cy"], "cn": z.get("cn"),
           "pol": z.get("pol", ""), "w": z.get("w", ""), "lat": z["lat"], "lng": z["lng"],
           "a": z.get("a", ""), "org": z.get("org", ""), "ref": z.get("ref", "")}
    if z.get("zy"):
        rec["zy"] = z["zy"]
    if d is not None:
        rec["d"] = int(round(d))
    if m:
        rec["m"] = m
    return rec


class _ZoneMatcher:
    """같은 시·군·구 스쿨존에서 이름 일치를 먼저, 없으면 150m 이내 좌표 일치로 연결한다."""

    def __init__(self, zones):
        self.zones = zones
        self.byname = defaultdict(list)
        for z in zones:
            self.byname[_znorm(z["n"])].append(z)

    def _near(self, lat, lng, limit=150.0):
        out = []
        if not lat or not lng:
            return out
        for z in self.zones:
            if abs(z["lat"] - lat) > 0.002 or abs(z["lng"] - lng) > 0.002:
                continue
            d = base.haversine(lat, lng, z["lat"], z["lng"]) * 1000
            if d <= limit:
                out.append((d, z))
        out.sort(key=lambda x: x[0])
        return out

    def match_school(self, name, kind_group, lat=None, lng=None):
        nm = _znorm(name)
        if kind_group == "초등학교":
            ok = {"초등학교", "특수학교", "대안학교", "외국인학교", "국제학교", "대안교육기관", "외국인교육기관", "학원"}
        elif kind_group == "특수학교":
            ok = {"특수학교", "초등학교"}
        else:
            ok = set()
        cands = [z for z in self.byname.get(nm, []) if (not ok or z["kd"] in ok)]
        if cands:
            cands.sort(key=lambda z: (-(z.get("cn") or 0), 0 if z["cy"] == "Y" else 1, z["n"]))
            z = cands[0]
            d = base.haversine(lat, lng, z["lat"], z["lng"]) * 1000 if (lat and lng) else None
            return _zone_pack(z, d, "name")
        if ok:
            for d, z in self._near(lat, lng):
                if z["kd"] in ok:
                    return _zone_pack(z, d, "coord")
        return None

    def match_kinder(self, name, lat=None, lng=None):
        nm = _znorm(name)
        cands = [z for z in self.byname.get(nm, []) if z["kd"] in ("유치원", "어린이집")]
        if cands:
            cands.sort(key=lambda z: (-(z.get("cn") or 0), 0 if z["cy"] == "Y" else 1, z["n"]))
            z = cands[0]
            d = base.haversine(lat, lng, z["lat"], z["lng"]) * 1000 if (lat and lng) else None
            return _zone_pack(z, d, "name")
        near = self._near(lat, lng)
        if not near:
            return None
        kd = [x for x in near if x[1]["kd"] == "유치원"]
        if kd:
            return _zone_pack(kd[0][1], kd[0][0], "coord")
        base_name = nm.replace("병설유치원", "").replace("부설유치원", "")
        el = [x for x in near if x[1]["kd"] == "초등학교" and x[1]["n"] and
              (_znorm(x[1]["n"]) == base_name or _znorm(x[1]["n"]) == nm)]
        if el:
            return _zone_pack(el[0][1], el[0][0], "coord")
        hel = [x for x in near if x[1]["kd"] == "어린이집" and
               (_znorm(x[1]["n"]) in nm or nm in _znorm(x[1]["n"]))]
        if hel:
            return _zone_pack(hel[0][1], hel[0][0], "coord")
        return None


def build_schools(coords, ordered_slugs, today) -> dict:
    schools = _load(ROOT / "data" / "neis_schools.json", []) or []
    meals_all = (_load(ROOT / "data" / "neis_meals.json", {}) or {}).get("schools", {})
    sched_all = (_load(ROOT / "data" / "neis_schedule.json", {}) or {}).get("schools", {})
    meals_meta = _load(ROOT / "data" / "meals_meta.json", {}) or {}
    sched_meta = _load(ROOT / "data" / "schedule_meta.json", {}) or {}
    classes_all = (_load(ROOT / "data" / "neis_classes.json", {}) or {}).get("schools", {})
    majors_all = (_load(ROOT / "data" / "neis_majors.json", {}) or {}).get("schools", {})
    tt_doc = _load(ROOT / "data" / "neis_timetable.json", {}) or {}
    tt_all = tt_doc.get("schools", {}) or {}
    si_all = (_load(ROOT / "data" / "schoolinfo.json", {}) or {}).get("schools", {})
    classes_meta = _load(ROOT / "data" / "classes_meta.json", {}) or {}
    majors_meta = _load(ROOT / "data" / "majors_meta.json", {}) or {}
    timetable_meta = _load(ROOT / "data" / "timetable_meta.json", {}) or {}
    si_meta = _load(ROOT / "data" / "schoolinfo_meta.json", {}) or {}
    tt_from, tt_to = tt_doc.get("from", "") or timetable_meta.get("from", ""), tt_doc.get("to", "") or timetable_meta.get("to", "")
    for d in (SCHOOLS_DIR, D_SCHOOLS):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    by_slug = defaultdict(list)
    for s in schools:
        if s.get("sido") and s.get("sigungu"):
            by_slug[base.region_slug(s["sido"], s["sigungu"])].append(s)

    # 🚸 어린이보호구역 매칭 — 같은 시·군·구 스쿨존에서 이름 일치 또는 150m 이내 좌표 일치
    zones_by = _safety_zones_by_slug()
    sz_map = {}
    for slug in ordered_slugs:
        zm = _ZoneMatcher(zones_by.get(slug, []))
        for x in by_slug.get(slug, []):
            kg = _kind_group(x.get("kind", ""))
            if kg not in ("초등학교", "특수학교"):
                continue
            v = si_all.get(x["id"]) or {}
            sz = zm.match_school(x["name"], kg, v.get("la"), v.get("lo"))
            if sz:
                sz_map[x["id"]] = sz

    stats = {}
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        kinds = Counter(_kind_group(x.get("kind", "")) for x in arr)
        stats[slug] = {"slug": slug, "count": len(arr), "kinds": kinds,
                       "withMeal": sum(1 for x in arr if x["id"] in meals_all),
                       "withSched": sum(1 for x in arr if x["id"] in sched_all),
                       "withClass": sum(1 for x in arr if (classes_all.get(x["id"]) or {}).get("n")),
                       "withMajor": sum(1 for x in arr if majors_all.get(x["id"])),
                       "withTT": sum(1 for x in arr if (tt_all.get(x["id"]) or {}).get("g")),
                       "withZone": sum(1 for x in arr if x["id"] in sz_map),
                       "withSI": sum(1 for x in arr if si_all.get(x["id"]))}

    js = SCHOOLS_JS.replace("%ALLERGY%", json.dumps(ALLERGY_NAMES, ensure_ascii=False)).replace("%MAJOR%", json.dumps(MAJOR_KW, ensure_ascii=False))
    meals_meta_from, meals_meta_to = meals_meta.get("from", ""), meals_meta.get("to", "")
    sched_from, sched_to = sched_meta.get("from", ""), sched_meta.get("to", "")

    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        st = stats[slug]
        sido = arr[0]["sido"] if arr else slug.split("-")[0]
        sigungu = arr[0]["sigungu"] if arr else slug.split("-", 1)[1]
        items = []
        for s in sorted(arr, key=lambda x: (_kind_group(x.get("kind", "")) != "초등학교", x["name"])):
            rec = _school_pack(s, meals_all.get(s["id"]), _compress_schedule(sched_all.get(s["id"], [])),
                               classes_all.get(s["id"]), majors_all.get(s["id"]), tt_all.get(s["id"]), si_all.get(s["id"]))
            if s["id"] in sz_map:
                rec["sz"] = sz_map[s["id"]]
            items.append(rec)
        payload = {"slug": slug, "sido": sido, "sigungu": sigungu, "count": len(items),
                   "withMeal": st["withMeal"], "withSched": st["withSched"],
                   "mealFrom": meals_meta_from, "mealTo": meals_meta_to, "schedFrom": sched_from, "schedTo": sched_to,
                   "ttFrom": tt_from, "ttTo": tt_to, "siYear": si_meta.get("year", ""),
                   "today": today.replace("-", ""), "updated": today, "items": items}
        (D_SCHOOLS / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # 2026-12-31 SEO — 정적 시설 이름 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
        ssr_rows = [(x["n"], x["i"], " · ".join(v for v in [x.get("k") or "", x.get("a") or ""] if v)) for x in items]
        ssr_block, empty_html = base.ssr_region_block("schools", slug, sigungu, "학교", ssr_rows,
                                                      "조건에 맞는 학교가 없습니다.", "검색어나 필터를 바꿔 보세요.")

        kinds = st["kinds"]
        kind_btns = [f'<button type="button" class="fbtn active" data-kind="ALL">전체 <small>{st["count"]:,}</small></button>']
        for kg in ("초등학교", "중학교", "고등학교", "특수학교", "기타"):
            if kinds.get(kg):
                kind_btns.append(f'<button type="button" class="fbtn" data-kind="{kg}">{kg} <small>{kinds[kg]:,}</small></button>')

        related = _regions_related(slug, sido, ordered_slugs, stats, "/schools/", lambda d: f'{d["count"]:,}곳', coords)
        if st["count"]:
            summary = (f"{E(sido)} {E(sigungu)}에는 초·중·고·특수·각종학교가 모두 {st['count']:,}곳 있습니다"
                       f" (초등학교 {kinds.get('초등학교', 0):,} · 중학교 {kinds.get('중학교', 0):,} · 고등학교 {kinds.get('고등학교', 0):,})."
                       + (f" 이 가운데 {st['withMeal']:,}곳은 이번 주 급식 식단을, {st['withSched']:,}곳은 이번 달·다음 달 학사일정을 확인할 수 있습니다." if (st["withMeal"] or st["withSched"]) else "")
                       + (f" 학급 편성 {st['withClass']:,}곳 · 이번 주 시간표 {st['withTT']:,}곳 · 학교알리미 공시정보(학생·학급·교원·동아리·방과후·급식) {st['withSI']:,}곳도 함께 볼 수 있습니다." if (st["withClass"] or st["withTT"] or st["withSI"]) else "")
                       + (f" 어린이보호구역(스쿨존)과 연결된 학교는 {st['withZone']:,}곳으로, 카드와 상세 화면에서 🚸 안전 배지와 CCTV 설치 대수·관할경찰서·도로폭을 바로 볼 수 있습니다." if st["withZone"] else ""))
        else:
            summary = f"{E(sido)} {E(sigungu)}에는 등록된 학교가 없습니다. 다른 지역을 선택해 주세요."
        h1 = f"{sigungu} 학교·급식·학사일정"
        title = f"{h1} (학교 {st['count']:,}곳) | {BRAND}"
        desc = f"{sido} {sigungu} 초·중·고·특수학교 {st['count']:,}곳의 위치·전화·홈페이지, 이번 주 급식 식단(알레르기 체크·경고), 시험·방학 D-day 학사일정, 학급·학생·교원·시간표·학교알리미 공시정보를 한눈에 확인하세요."
        cfg = json.dumps({"slug": slug, "sido": sido, "sigungu": sigungu, "today": today.replace("-", ""), "siYear": si_meta.get("year", ""), "ttFrom": tt_from, "ttTo": tt_to, "schedFrom": sched_from, "schedTo": sched_to}, ensure_ascii=False)
        crumbs = [("홈", "/"), ("학교·급식·학사", "/schools/"), (sigungu, "")]
        body = (
            base.top_html(crumbs, active="schools", tab="schools", loc_region=slug, today=today, loc_base="/schools/", loc_text="학교 보기")
            + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">학교 {st['count']:,}곳 · 급식 {st['withMeal']:,} · 학사 {st['withSched']:,} · 시간표 {st['withTT']:,} · 공시 {st['withSI']:,}</span></h1>
  <p class="summary">{summary}</p>
</header>
<div class="kpis">
  <div class="kpi"><div class="num">{st['count']:,}</div><div class="lbl">전체 학교 (초·중·고·특수)</div></div>
  <div class="kpi"><div class="num">{kinds.get('초등학교', 0):,} · {kinds.get('중학교', 0):,} · {kinds.get('고등학교', 0):,}</div><div class="lbl">초 · 중 · 고 (특수·기타 {kinds.get('특수학교', 0) + kinds.get('기타', 0):,})</div></div>
  <div class="kpi"><div class="num">{st['withMeal']:,}</div><div class="lbl">급식 식단 ({_md(meals_meta_from)}~{_md(meals_meta_to)})</div></div>
  <div class="kpi"><div class="num">{st['withSched']:,}</div><div class="lbl">학사일정 ({_md(sched_from)}~{_md(sched_to)})</div></div>
  <div class="kpi"><div class="num">{st['withZone']:,}</div><div class="lbl">🚸 어린이보호구역 연결</div></div>
</div>
<section class="controls card" aria-label="학교 검색과 필터">
  <div class="csearch"><span class="bs-ic">{base.SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="학교명·동네 검색 (예: 목포고, 초등학교)" autocomplete="off" aria-label="학교명·동네 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <label class="sr-only" for="sort">정렬</label>
    <select id="sort" aria-label="정렬">
      <option value="name">이름순</option>
      <option value="meal">오늘 급식 있는 학교 먼저</option>
      <option value="sched">학사일정 많은 순</option>
    </select>
    <label class="toggle"><input type="checkbox" id="mealOnly"> 오늘 급식 있는 학교만</label>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="학교급 필터">
    <span class="chip-l">학교급</span>
    {''.join(kind_btns)}
  </div>
  <div class="alg-box" id="algBox">
    <button type="button" class="alg-toggle" id="algToggle" aria-expanded="false" aria-controls="algPanel">🚨 내 아이 알레르기 체크 <span class="alg-count" id="algCount"></span></button>
    <div class="alg-panel" id="algPanel" hidden>
      <div class="alg-lead">아이에게 해당하는 알레르기 유발물질을 고르면 급식 메뉴 중 그 재료가 든 요리에 <b>⚠️ 경고</b>가 붙고, 식단 위에 요약이 표시됩니다. 선택은 이 브라우저에만 저장됩니다.</div>
      <div class="alg-chips" id="algChips" role="group" aria-label="알레르기 유발물질 선택"></div>
      <div class="alg-actions">
        <label class="toggle"><input type="checkbox" id="algAvoid"> 오늘 급식에 고른 알레르기가 있는 학교 숨기기</label>
        <button type="button" class="creset" id="algClear">선택 해제</button>
      </div>
    </div>
  </div>
</section>
<div class="result-bar"><span>학교 <strong id="resultCount">{st['count']:,}</strong>곳</span><span class="note" id="activeFilters">급식 식단은 나이스(NEIS) 등록 기준 · 이번 주(최근~예정) 기준</span></div>
<div class="loading" id="loading" style="display:none"></div>
{ssr_block}
<div class="list" id="skeleton" aria-hidden="true">{base.skeleton_cards(6)}</div>
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
<section class="card" aria-label="급식·학사 안내">
  <h2 style="margin-top:0">급식·학사일정 읽는 법</h2>
  <details class="guide"><summary>알레르기 번호·급식 기준 안내 <span>펼쳐 보기</span></summary>
    <ul>
      <li>급식 식단은 학교가 나이스(NEIS)에 등록한 <b>식단표</b>입니다. 휴업·방학·재량휴업일에는 식단이 없고, 실제 배식은 달라질 수 있습니다.</li>
      <li>요리명 옆 숫자는 <b>알레르기 유발물질 번호</b>입니다: 1 난류 · 2 우유 · 3 메밀 · 4 땅콩 · 5 대두 · 6 밀 · 7 고등어 · 8 게 · 9 새우 · 10 돼지고기 · 11 복숭아 · 12 토마토 · 13 아황산류 · 14 호두 · 15 닭고기 · 16 쇠고기 · 17 오징어 · 18 조개류 · 19 잣.</li>
      <li><b>학사일정</b>은 이번 달 1일부터 다음 달 말일까지 학교가 나이스에 등록한 일정입니다. 같은 일정이 여러 날 이어지면 기간으로 합쳐 보여 줍니다.</li>
      <li>'재량휴업일·공휴일' 표시는 그날이 수업일에서 빠지는 날이라는 뜻입니다.</li>
      <li><b>내 아이 알레르기 체크</b>: 상단 <b>🚨 내 아이 알레르기 체크</b>에서 아이에게 해당하는 알레르기(우유·난류·땅콩·밀·새우 등)를 고르면, 급식 메뉴 중 해당 재료가 든 요리에 <b>⚠️</b> 경고가 붙고 식단 위에 요약 안내가 나옵니다. '오늘 급식에 고른 알레르기가 있는 학교 숨기기'를 켜면 목록에서도 걸러 줍니다. 알레르기 번호 배지에 마우스를 올리거나 탭하면 재료 이름이 보입니다.</li>
      <li><b>D-day 배지</b>: 학사일정의 시험(📝)·방학·개학(🏖️)·행사(🎉) 일정에 오늘 기준 <b>D-N</b> 배지가 붙습니다. 오늘이 그 기간이면 <b>D-day</b>로 표시됩니다.</li>
      <li><b>학급·학생·교원·시간표</b>: 나이스(NEIS) 학급정보(classInfo)의 학년별 학급 수, 학과정보(schoolMajorinfo)의 계열·학과, 이번 주 시간표(학년별 대표 학급 기준)를 보여 줍니다.</li>
      <li><b>학교알리미 공시정보</b>: 학교알리미 OpenAPI의 학년별·학급별 학생수, 직위별 교원, 동아리, 방과후학교, 급식 실시 현황, 수업일수·수업시수, 성별 학생수를 함께 보여 줍니다. 공시 시점에 따라 실제와 다를 수 있습니다.</li>
      <li><b>🚸 어린이보호구역(스쿨존)</b>: 전국어린이보호구역표준데이터에서 같은 시·군·구의 스쿨존을 이름으로 맞추고, 이름이 다르면 학교 좌표 반경 150m 이내 여부로 연결했습니다. 카드·상세 화면의 <b>🚸 어린이보호구역 · CCTV N대</b> 배지와 관할경찰서·보호구역 도로폭·좌표를 확인하세요.</li>
    </ul>
  </details>
  <div class="tab-cta"><a href="/safety/{slug}.html">🚸 {E(sigungu)} 어린이보호구역·CCTV 전체 보기</a></div>
</section>
{base.ad_slot("Google AdSense 광고 영역 (학교 하단)")}
{related}
<p class="note" style="margin-top:22px;">* 학교 기본정보·학급·학과·급식 식단·학사일정·시간표는 교육부 나이스(NEIS) 개방 포털 데이터를, 학생수·교원·동아리·방과후·급식 운영·수업시수 등은 학교알리미(한국교육학술정보원) 정보공시 데이터를 기준으로 합니다. 급식 식단은 전남·광주 지역 학교를 우선 수집해 제공하며, 실제 식단·일정·공시값은 학교 사정에 따라 달라질 수 있습니다.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dd-row dlg-dd" id="dDday" style="display:none"></div>
    <div class="dlg-tools"><button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button></div>
    <div class="dlg-section-t" id="dMealTitle" style="display:none">이번 주 급식 식단</div>
    <div id="dMeals" style="display:none"></div>
    <p class="dlg-note" id="dMealNote" style="display:none;margin-top:0;">* 요리명 옆 숫자 배지에 마우스를 올리거나 탭하면 알레르기 유발물질 이름이 보입니다 (1 난류·2 우유·3 메밀·4 땅콩·5 대두·6 밀·7 고등어·8 게·9 새우·10 돼지고기·11 복숭아·12 토마토·13 아황산류·14 호두·15 닭고기·16 쇠고기·17 오징어·18 조개류·19 잣).</p>
    <div class="dlg-section-t" id="dSchedTitle" style="display:none">학사일정 (이번 달·다음 달)</div>
    <div class="sched-list" id="dSched" style="display:none"></div>
    <div class="dlg-section-t" id="dClassTitle" style="display:none">학급·학생·교원</div>
    <div id="dClass" style="display:none"></div>
    <div class="dlg-section-t" id="dTTTitle" style="display:none">이번 주 시간표</div>
    <div id="dTT" style="display:none"></div>
    <div class="dlg-section-t" id="dSITitle" style="display:none">학교알리미 공시정보 (동아리·방과후·급식·수업)</div>
    <div id="dSI" style="display:none"></div>
    <div class="dlg-section-t" id="dSafetyTitle" style="display:none">🚸 어린이보호구역 · CCTV 안전 정보</div>
    <div id="dSafety" style="display:none"></div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn teal" id="dTel" href="#">📞 전화 걸기</a>
      <a class="btn ghost" id="dHome" target="_blank" rel="noopener">🏠 홈페이지</a>
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
      <button type="button" class="btn ghost" id="dShare">🔗 링크 공유·복사</button>
    </div>
    <p class="dlg-note">* 나이스(NEIS) 공개 데이터 기준입니다. 급식·학사일정은 학교 사정에 따라 바뀔 수 있으니 학교 홈페이지·가정통신문을 함께 확인해 주세요.</p>
  </div>
</dialog>
<script>window.__SCHOOLS__ = {cfg};</script>
<script>{js}</script>
"""
            + base.footer_html(today, active="schools")
        )
        ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "학교·급식·학사", "item": f"{SITE}/schools/"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE}/schools/{slug}.html"}]}
        (SCHOOLS_DIR / f"{slug}.html").write_text(base.page_shell(title, desc, f"{SITE}/schools/{slug}.html", body, json_ld=ld), encoding="utf-8")

    reg_rows = []
    for slug in ordered_slugs:
        st = stats[slug]
        c = coords[slug]
        sido, sigungu = slug.split("-", 1)
        reg_rows.append({"slug": slug, "sido": sido, "sigungu": sigungu, "n": st["count"],
                         "elem": st["kinds"].get("초등학교", 0), "mid": st["kinds"].get("중학교", 0),
                         "high": st["kinds"].get("고등학교", 0), "spec": st["kinds"].get("특수학교", 0) + st["kinds"].get("기타", 0),
                         "meal": st["withMeal"], "sched": st["withSched"], "tt": st["withTT"], "si": st["withSI"],
                         "cls": st["withClass"], "mj": st["withMajor"], "lat": c["lat"], "lng": c["lng"]})
    (DATA / "schools_index.json").write_text(json.dumps({"v": 1, "generated": today, "total": sum(r["n"] for r in reg_rows), "regions": reg_rows},
                                                        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # 다가오는 학사일정 (전국, 메이저 이벤트만)
    id2school = {s["id"]: s for s in schools}
    td = date(int(today[:4]), int(today[5:7]), int(today[8:10]))
    limit = td + timedelta(days=14)
    up = []
    for sid, evs in sched_all.items():
        s = id2school.get(sid)
        if not s:
            continue
        for e in evs:
            try:
                ed = date(int(e[0][:4]), int(e[0][4:6]), int(e[0][6:8]))
            except Exception:
                continue
            if td <= ed <= limit and any(k in e[1] for k in MAJOR_KW) and "토요" not in e[1]:
                up.append({"d": e[0], "n": e[1], "school": s["name"], "slug": base.region_slug(s["sido"], s["sigungu"])})
    up.sort(key=lambda x: (x["d"], x["school"]))
    seen_ev = set()
    up_uniq = []
    for x in up:
        k = (x["d"], x["n"], x["slug"])
        if k in seen_ev:
            continue
        seen_ev.add(k)
        up_uniq.append(x)
    ev_tipes = up_uniq[:12]
    ids = {s["id"] for s in schools if s["id"] in meals_all}
    ms = {"from": meals_meta_from, "to": meals_meta_to, "schools": 0, "meals": 0}
    if meals_meta:
        ms = {"from": meals_meta.get("from", ""), "to": meals_meta.get("to", ""),
              "schools": meals_meta.get("schools_with_meals", 0), "meals": meals_meta.get("meals", 0)}

    mapped = [s for s in schools if s.get("sido") and s.get("sigungu") and base.region_slug(s["sido"], s["sigungu"]) in coords]
    _schools_index_page(reg_rows, stats, ordered_slugs, coords, today, sum(r["n"] for r in reg_rows), ev_tipes, meals_meta, sched_meta, mapped, meals_all)
    return {"stats": stats, "reg_rows": reg_rows}


def _schools_index_page(reg_rows, stats, ordered_slugs, coords, today, total, upcoming, meals_meta, sched_meta, schools, meals_all):
    counts = {r["slug"]: r["n"] for r in reg_rows}
    kinds = Counter(_kind_group(s.get("kind", "")) for s in schools)
    with_meal = sum(1 for s in schools if s["id"] in meals_all)
    with_tt = sum(r.get("tt", 0) for r in reg_rows)
    with_si = sum(r.get("si", 0) for r in reg_rows)
    with_cls = sum(r.get("cls", 0) for r in reg_rows)
    up_html = ""
    if upcoming:
        items = "".join(
            f'<div class="sched-item major"><span class="sd">{_md(x["d"])}({_dow(x["d"])})</span>'
            f'<span class="sn">{E(x["n"])} <span class="sg">·</span> <a href="/schools/{x["slug"]}.html?q={E(x["school"])}" style="color:var(--forest-d);font-weight:700;text-decoration:underline;text-underline-offset:2px;">{E(x["school"])}</a></span></div>'
            for x in upcoming)
        up_html = (f'<section style="margin:8px 0 18px"><div class="sec-head"><h2>다가오는 학사일정 <span class="h2-sub">앞으로 2주 · 방학식·시험·개학 등</span></h2>'
                   f'<span class="sub">전국 {len(schools):,}교 기준</span></div><div class="sched-list">{items}</div></section>')
    hero = (f'<p class="eyebrow">전국 초·중·고·특수학교 아카이브 · 나이스(NEIS) 등록 기준</p>'
            f'<h1>우리 동네 학교, 급식·학사일정까지<br>한눈에</h1>'
            f'<p class="lead">전국 <b class="num">{total:,}곳</b> 초·중·고·특수·각종학교의 위치·전화·홈페이지와 이번 주 <b>급식 식단(알레르기 체크·⚠️ 경고)</b>, 시험·방학 <b>D-day</b>가 붙는 <b>학사일정</b>, <b>학급·학생·교원·이번 주 시간표</b>, <b>학교알리미 공시정보</b>(동아리·방과후·급식)까지 시·군·구별로 확인하세요. 내 위치를 켜면 가장 가까운 시·군·구의 학교 목록을 바로 보여 드립니다.</p>'
            f'<div class="quick-stats num" aria-label="전국 학교 통계">'
            f'<span>전국 학교 <b>{total:,}</b>곳</span><span>초 · 중 · 고 <b>{kinds.get("초등학교", 0):,} · {kinds.get("중학교", 0):,} · {kinds.get("고등학교", 0):,}</b></span>'
            f'<span>급식 식단 <b>{with_meal:,}</b>곳</span><span>학사일정 <b>{total:,}</b>곳</span><span>학급 편성 <b>{with_cls:,}</b>곳</span><span>시간표 <b>{with_tt:,}</b>곳</span><span>학교알리미 공시 <b>{with_si:,}</b>곳</span></div>'
            f'<div class="tab-cta"><a href="/schools/{base.region_slug("전라남도", "목포시")}.html">📍 목포시 학교 보기</a></div>')
    body_extra = f'{up_html}{base.ad_slot("Google AdSense 광고 영역 (학교 메인)")}'
    faq = [
        ("급식 식단은 어디까지 볼 수 있나요?",
         f"<p>나이스(NEIS)에 등록된 급식 식단을 전남·광주 지역 학교 <b>{with_meal:,}곳</b>을 중심으로 수집했습니다. 기간은 {E(meals_meta.get('from',''))[:4]}.{E(meals_meta.get('from',''))[4:6]}.{E(meals_meta.get('from',''))[6:8] or '-'} ~ 같은 형식의 이번 주(최근~예정)이며, 공휴일·방학·재량휴업일에는 식단이 없습니다.</p>"),
        ("학사일정에는 어떤 내용이 있나요?",
         f"<p>이번 달 1일부터 다음 달 말일까지(<b>{E(sched_meta.get('from',''))}~{E(sched_meta.get('to',''))}</b>) 학교별 방학식·개학식·종업식·졸업식·시험·재량휴업일·공휴일 등을 보여 줍니다. 같은 일정이 여러 날 이어지면 기간으로 합쳐 표시합니다.</p>"),
        ("알레르기 번호는 어떻게 읽나요?",
         "<p>요리명 옆 숫자는 알레르기 유발물질 번호입니다. 1 난류 · 2 우유 · 3 메밀 · 4 땅콩 · 5 대두 · 6 밀 · 7 고등어 · 8 게 · 9 새우 · 10 돼지고기 · 11 복숭아 · 12 토마토 · 13 아황산류 · 14 호두 · 15 닭고기 · 16 쇠고기 · 17 오징어 · 18 조개류 · 19 잣. 번호 배지에 마우스를 올리거나 탭하면 재료 이름이 보입니다.</p>"
         "<p>각 시·군·구 학교 페이지 상단 <b>🚨 내 아이 알레르기 체크</b>에서 아이에게 해당하는 알레르기(우유·난류·땅콩·밀·새우 등)를 고르면, 그 재료가 든 급식 메뉴에 <b>⚠️ 경고</b>가 붙고 식단 위에 요약이 표시됩니다. '오늘 급식에 고른 알레르기가 있는 학교 숨기기'로 목록에서 걸러 볼 수도 있습니다.</p>"),
        ("시험·방학 D-day 배지와 시간표는 무엇인가요?",
         f"<p>학사일정의 시험(📝)·방학·개학(🏖️)·행사(🎉) 일정에 오늘 기준 <b>D-N</b> 배지가 붙고, 오늘이 그 기간이면 <b>D-day</b>로 표시됩니다. 이번 주 시간표는 나이스(NEIS) 시간표 API로 받은 학년별 대표 학급 시간표(<b>{with_tt:,}곳</b>)이며, 학교가 등록하지 않은 경우 표시되지 않습니다.</p>"),
        ("학교알리미 공시정보에는 어떤 내용이 있나요?",
         f"<p>학교알리미 OpenAPI의 학년별·학급별 학생수(학급수·학급당 학생수·교사수), 직위별 교원 현황, 동아리 활동, 방과후학교(초등돌봄교실 포함), 급식 실시 현황(운영방식·급식률·영양사·조리사·조리원), 수업일수·수업시수, 성별 학생수를 학교별로 보여 줍니다(전국 <b>{with_si:,}곳</b> 연결). 공시 시점에 따라 실제와 다를 수 있습니다.</p>"),
    ]
    sources = [
        "<strong>학교 기본정보·급식 식단·학사일정·학급·학과·시간표:</strong> 교육부 나이스(NEIS) 교육정보 개방 포털 (open.neis.go.kr) — schoolInfo · mealServiceDietInfo · SchoolSchedule · classInfo · schoolMajorinfo · elsTimetable/misTimetable/hisTimetable/spsTimetable",
        "<strong>학생수·교원·동아리·방과후·급식 운영·수업시수·성별 학생수:</strong> 학교알리미(한국교육학술정보원) OpenAPI (schoolinfo.go.kr) — 정보공시 정형 항목",
        "<strong>학교 수:</strong> 전국 초·중·고·특수·각종학교 12,533곳(재외 한국학교 제외)",
        "<strong>학사일정:</strong> 이번 달·다음 달(2개월) — 학교별 등록 일정",
        "<strong>급식:</strong> 전남·광주 지역 학교 우선 수집 — 나이스 등록 식단표 기준",
        "데이터 기준일: " + E(today) + " · 문의: " + E(base.CONTACT_EMAIL),
    ]
    html_text = _index_page(
        tab_key="schools", tab_name="학교·급식·학사", basepath="/schools/", label="학교",
        hero_html=hero, body_extra=body_extra, counts=counts, ordered_slugs=ordered_slugs, coords=coords,
        fn_count=lambda s: f'{counts.get(s, 0):,}곳', today=today, faq=faq, sources=sources,
        index_path="/data/schools_index.json",
        title=f"학교·급식·학사일정 | {BRAND}",
        desc=f"전국 초·중·고·특수학교 {total:,}곳의 위치·전화·홈페이지, 이번 주 급식 식단(알레르기 체크·경고), 시험·방학 D-day 학사일정, 학급·학생·교원·시간표·학교알리미 공시정보를 시·군·구별로 확인하세요.",
        dist=False,
    )
    (SCHOOLS_DIR / "index.html").write_text(html_text, encoding="utf-8")


def _index_page(tab_key, tab_name, basepath, label, hero_html, body_extra, counts, ordered_slugs, coords,
                fn_count, today, faq, sources, index_path, title, desc, near_name=None, dist=True):
    cfg_obj = {"index": index_path, "base": basepath, "name": near_name or tab_name, "label": label,
               "skip": ["region-head", "kpis"]}
    if not dist:
        cfg_obj["dist"] = False   # 거리순 정렬이 없는 탭(예: 학교 — 좌표 없음)은 배너에 '가까운 순'을 쓰지 않는다
    cfg = json.dumps(cfg_obj, ensure_ascii=False)
    near_js = (r"""
<script>(function(){
  if (window.AInstant) window.AInstant.bind(__CFG__);
})();</script>
""").replace("__CFG__", cfg)
    faq_blocks = "".join(f'<details{" open" if i == 0 else ""}><summary>{E(q)}</summary><div class="faq-a">{a}</div></details>' for i, (q, a) in enumerate(faq))
    src_items = "".join(f"<li>{s}</li>" for s in sources)
    rcount = f'{len(counts)}개 지역'
    body = (
        base.top_html([("홈", "/"), (tab_name, "")], active=tab_key, tab=tab_key, today=today, loc_base=basepath, loc_text=f"{tab_name} 보기")
        + f"""
<section class="hero tab-hero">
{hero_html}
</section>
<section class="nearhome-wrap" id="nearHome" aria-live="polite" hidden></section>
<section class="instant-wrap" id="instantList" aria-live="polite" hidden aria-label="내 위치 기준 가까운 목록"></section>
{body_extra}
<div class="sec-head" id="regions"><h2>전국 시·군·구 {E(tab_name)} 찾기</h2><span class="sub">총 {len(counts)}개 지역 · 지역명으로 바로 걸러 보세요</span></div>
<div class="tools"><div class="rfilter"><span class="bs-ic"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/></svg></span>
<input id="rq" type="search" placeholder="지역명으로 빠르게 찾기 (예: 목포, 강남, 수원)" autocomplete="off" aria-label="지역명 필터"><button type="button" class="bs-clear" data-clear="rq" aria-label="지역명 지우기" style="right:6px;width:28px;height:28px;font-size:16px">×</button></div>
<span id="rcount" class="num">{rcount}</span></div>
{_priority_chips_html(ordered_slugs, counts, basepath, fn_count)}
<div class="sec-head"><h2>시·도별 현황</h2><span class="sub">기준일 {E(today)}</span></div>
{_sido_cards_html(ordered_slugs, counts, basepath)}
<div class="sec-head" style="margin-top:34px;"><h2>전국 시·군·구 전체 목록</h2><span class="sub">많은 순</span></div>
{_tab_region_list_html(ordered_slugs, counts, basepath, fn_count)}
<h2>자주 묻는 질문</h2><div class="faq">{faq_blocks}</div>
<div class="card source-box"><h2>데이터 안내</h2><ul>{src_items}</ul></div>
{near_js}
<script>(function(){{ var rq=document.getElementById('rq'), rc=document.getElementById('rcount');
  if(rq){{ var blocks=[].slice.call(document.querySelectorAll('.sido-block')), chips=[].slice.call(document.querySelectorAll('.sido-block .region-chip'));
    function run(){{ var v=rq.value.trim().toLowerCase(), ks=v.split(/\\s+/).filter(Boolean), n=0;
      chips.forEach(function(c){{ var hay=(c.getAttribute('data-name')||'').toLowerCase(); var ok=ks.every(function(k){{return hay.indexOf(k)!==-1;}}); c.classList.toggle('hide',!ok); if(ok)n++; }});
      blocks.forEach(function(b){{ b.classList.toggle('hide', !b.querySelector('.region-chip:not(.hide)')); }});
      rc.textContent = v ? ("'"+rq.value.trim()+"' 지역 "+n+"곳") : (chips.length+"개 지역"); }}
    rq.addEventListener('input', run); run(); }} }})();</script>
"""
        + base.footer_html(today, active=tab_key)
    )
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": tab_name, "url": f"{SITE}{basepath}"}
    return base.page_shell(title, desc, f"{SITE}{basepath}", body, json_ld=ld)


def _priority_chips_html(ordered_slugs, counts, basepath, fn_count):
    chips = []
    for s in ordered_slugs:
        sido, sigungu = s.split("-", 1)
        if sido not in PRIORITY_SIDOS:
            continue
        chips.append(f'<a class="region-chip pri" href="{basepath}{s}.html" data-name="{E(sido + " " + sigungu)}">{E(sigungu)} <small>{fn_count(s)}</small></a>')
    return ('<section aria-label="전남·광주 우선 지역" style="margin-top:8px;"><div class="sec-head" id="priority">'
            '<h2>전남·광주 우선 지역</h2><span class="sub">전남 22개 시·군 + 광주 5개 구</span></div>'
            f'<div class="region-grid" id="priorityGrid">{"".join(chips)}</div></section>')


def _sido_cards_html(ordered_slugs, counts, basepath):
    by_sido = defaultdict(int)
    for s in ordered_slugs:
        by_sido[s.split("-", 1)[0]] += counts.get(s, 0)
    mx = max(by_sido.values()) if by_sido else 1
    cards = []
    for sido in sorted(by_sido, key=lambda x: (SIDO_ORDER.index(x) if x in SIDO_ORDER else 99, x)):
        cnt = by_sido[sido]
        pct = cnt / mx * 100 if mx else 0
        cards.append(
            f'<a class="sido-card card" href="#sido-{base.slugify(sido)}"><div class="top"><span class="nm">{E(sido)}</span>'
            f'<span class="cnt num">{cnt:,}곳</span></div><div class="bar"><i style="width:{pct:.1f}%"></i></div>'
            f'<div class="meta">시·군·구별로 보기</div></a>')
    return '<div class="sido-grid">' + "".join(cards) + '</div>'


def _tab_region_list_html(ordered_slugs, counts, basepath, fn_count):
    by_sido = defaultdict(list)
    for s in ordered_slugs:
        by_sido[s.split("-", 1)[0]].append(s)
    blocks = []
    for sido in sorted(by_sido, key=lambda x: (SIDO_ORDER.index(x) if x in SIDO_ORDER else 99, x)):
        ss = sorted(by_sido[sido], key=lambda x: (-counts.get(x, 0), x))
        chips = "".join(
            f'<a class="region-chip{" pri" if sido in PRIORITY_SIDOS else ""}" href="{basepath}{s}.html" data-name="{E(sido + " " + s.split("-", 1)[1])}">{E(s.split("-", 1)[1])} <small>{fn_count(s)}</small></a>'
            for s in ss)
        tot = sum(counts.get(x, 0) for x in ss)
        blocks.append(f'<div class="sido-block" id="sido-{base.slugify(sido)}"><h3>{E(sido)} <span>{tot:,}곳 · {len(ss)}개 시군구</span></h3><div class="region-grid">{chips}</div></div>')
    return "".join(blocks)


# ---------------------------------------------------------------------------
# /kids/ — 유치원 (유치원알리미 공시정보)
# ---------------------------------------------------------------------------
KIDS_JS = COMMON_JS + r"""
(function(){
  var CFG = window.__KIDS__ || {};
  var ITEMS=[], VIEW=[], shown=0, PAGE=30, cur=null;
  var state={ q:"", est:"ALL", smart:{}, sort:"name" };
  var $ = function(s){ return document.querySelector(s); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["kids"] || "";
  var EST_CLS={ "공립":"k-elem", "사립":"k-kids", "국립":"k-spec" };
  var FAV_TYPE = "kids";
  function szBadge(z){ var t='🚸 어린이보호구역'; if(z.cy==='Y') t+=' · CCTV '+(z.cn?z.cn+'대':'설치'); else t+=' · CCTV 없음'; return t; }
  function renderSafety(it){
    var box=$('#dSafety'), title=$('#dSafetyTitle'); if(!box||!title) return;
    box.textContent=''; var z=it.sz;
    if(!z){ title.style.display='none'; box.style.display='none'; return; }
    title.style.display='flex'; box.style.display='block';
    var wrap=el('div','sz-box');
    wrap.appendChild(el('div','sz-h', szBadge(z)+'  ·  '+z.n+' ('+z.kd+')'));
    wrap.appendChild(el('div','sz-d', '관할경찰서 '+(z.pol||'미등록')+' · 보호구역 도로폭 '+(z.w?z.w+'m':'-')+' · CCTV '+(z.cy==='Y'?('설치 '+(z.cn?z.cn+'대':'대수 미상')):'미설치')+' · 좌표 '+Number(z.lat).toFixed(5)+', '+Number(z.lng).toFixed(5)));
    var d2=el('div','sz-d');
    d2.appendChild(document.createTextNode('스쿨존 주소 '+(z.a||'-')+' · 관리기관 '+(z.org||'-')+' · 기준일 '+(z.ref||'-')+' · '));
    var a=el('a','', '🚸 어린이보호구역 탭에서 보기 →'); a.href='/safety/'+(CFG.slug||'')+'.html#'+encodeURIComponent(z.i); d2.appendChild(a);
    wrap.appendChild(d2); box.appendChild(wrap);
  }
  function favSnap(it){ return { k:FAV_TYPE, id:it.i, name:it.n, cat:it.est||estGroup(it), type:"", meta:"학급 "+clTotal(it)+"개 · 정원 "+Number(it.prm||0).toLocaleString('ko-KR')+"명 · 원아 "+ppTotal(it).toLocaleString('ko-KR')+"명 · 충원율 "+fillRate(it)+"%", addr:it.a||"", phone:it.t||"", href:location.pathname+"#"+encodeURIComponent(it.i), label:(CFG.sido||"")+" "+(CFG.sigungu||"") }; }
  function toggleFav(it){ if(window.AStore) AStore.toggleFav(favSnap(it)); }
  var listEl=$("#list"), moreEl=$("#more"), emptyEl=$("#empty"), skelEl=$("#skeleton"), countEl=$("#resultCount"), qEl=$("#q"), sortEl=$("#sort"), resetEl=$("#resetBtn"), afEl=$("#activeFilters");
  function estGroup(it){ var e=it.est||""; if(e.indexOf("국립")>=0) return "국립"; if(e.indexOf("공립")>=0) return "공립"; if(e.indexOf("사립")>=0) return "사립"; return "기타"; }
  function coords(){ var G=window.AGeo; if(G){ var c=G.coords(); if(c) return {lat:c.lat, lng:c.lng}; } return null; }
  function dist(it, c){ if(!c||!it.lat||!it.lng) return 1e9; var R=6371, r=Math.PI/180, dp=(it.lat-c.lat)*r, dl=(it.lng-c.lng)*r, a=Math.sin(dp/2)*Math.sin(dp/2)+Math.cos(c.lat*r)*Math.cos(it.lat*r)*Math.sin(dl/2)*Math.sin(dl/2); return 2*R*Math.asin(Math.sqrt(a)); }
  function ppTotal(it){ return (it.pp||[]).reduce(function(a,b){return a+b;},0); }
  function clTotal(it){ return (it.cl||[]).reduce(function(a,b){return a+b;},0); }
  function fillRate(it){ var p=ppTotal(it), c=it.prm||0; return c? Math.round(p/c*100):0; }
  function flags(it){ var f=[]; if(it.bu&&it.bu.y==="Y") f.push("bus"); if(it.af&&((it.af.pm||0)+(it.af.in||0))>0) f.push("aft"); if((it.cl||[])[4]) f.push("sp"); if(it.ml&&(it.ml.k||0)>0) f.push("meal"); return f; }
  function hay(it){ return (it.n+" "+it.a+" "+(it.est||"")+" "+(it.of||"")+" "+(it.so||"")).toLowerCase(); }
  function match(it){
    if(state.est==="공립"||state.est==="사립"||state.est==="국립"){ if(estGroup(it)!==state.est) return false; }
    if(state.est==="병설" && (it.est||"").indexOf("병설")<0) return false;
    if(state.est==="단설" && (it.est||"").indexOf("단설")<0) return false;
    var fl=null;
    for(var k in state.smart){ if(!state.smart[k]) continue; if(!fl) fl=flags(it); if(fl.indexOf(k)<0) return false; }
    if(state.q){ var ks=state.q.toLowerCase().split(/\s+/).filter(Boolean); for(var i=0;i<ks.length;i++) if(it._hay.indexOf(ks[i])<0) return false; }
    return true;
  }
  function sortList(arr){ var s=state.sort; var c=(s==="dist")?coords():null; if(s==="dist" && !c) s="name"; return arr.sort(function(x,y){
    if(s==="dist") return dist(x,c)-dist(y,c)||x.n.localeCompare(y.n,'ko');
    if(s==="cap") return (y.prm||0)-(x.prm||0)||x.n.localeCompare(y.n,'ko');
    if(s==="pp") return ppTotal(y)-ppTotal(x)||x.n.localeCompare(y.n,'ko');
    if(s==="fill") return fillRate(y)-fillRate(x)||x.n.localeCompare(y.n,'ko');
    return x.n.localeCompare(y.n,'ko'); }); }
  function card(it){
    var art=el('article','ac-card'); art.setAttribute('data-id', it.i);
    var main=el('button','ac-main'); main.type='button'; main.setAttribute('aria-label', it.n+' 상세 보기');
    var top=el('div','ac-top'), bd=el('div','ac-badges');
    bd.appendChild(el('span','badge '+(EST_CLS[estGroup(it)]||'k-etc'), it.est||'유치원'));
    if(it.sz) bd.appendChild(el('span','badge sz'+(it.sz.cy==='Y'?'':' no'), szBadge(it.sz)));
    var ft=flags(it); var c0=coords(), distTxt='';
    if(c0&&it.lat&&it.lng){ var dd0=dist(it,c0); if(dd0<1e8) distTxt='📍 '+(dd0<1?(Math.round(dd0*1000)+'m'):(dd0.toFixed(1)+'km'))+' · '; }
    top.appendChild(bd);
    top.appendChild(el('span','ac-price', '정원 '+Number(it.prm||0).toLocaleString('ko-KR')+' · 원아 '+ppTotal(it).toLocaleString('ko-KR')));
    main.appendChild(top);
    main.appendChild(el('div','ac-name', it.n));
    var ppp=it.pp||[], segs=[];
    if((ppp[0]||0)+(ppp[1]||0)+(ppp[2]||0)>0){ segs.push('만3세 '+(ppp[0]||0),'만4세 '+(ppp[1]||0),'만5세 '+(ppp[2]||0)); }
    if((ppp[3]||0)>0) segs.push('혼합 '+ppp[3]);
    if((ppp[4]||0)>0) segs.push('특수 '+ppp[4]);
    var ageMeta = segs.length ? (segs.join(' · ')+'명') : ('원아 '+ppTotal(it).toLocaleString('ko-KR')+'명');
    var badgeTxt=[]; if(ft.indexOf('bus')>=0) badgeTxt.push('통학차량'); if(ft.indexOf('aft')>=0) badgeTxt.push('방과후');
    main.appendChild(el('div','ac-meta', distTxt+'학급 '+clTotal(it)+'개 · '+ageMeta+' · 충원율 '+fillRate(it)+'%'+(badgeTxt.length?' · '+badgeTxt.join(' · '):'')));
    main.appendChild(el('div','ac-addr', it.a||''));
    main.addEventListener('click', function(){ openDetail(it); });
    art.appendChild(main);
    var acts=el('div','ac-acts');
    var favB=el('button','act-btn fav'); favB.type='button'; favB.setAttribute('data-fav-toggle', it.i); favB.setAttribute('data-fav-type', FAV_TYPE); favB.setAttribute('aria-pressed','false'); favB.textContent='☆ 찜';
    favB.addEventListener('click', function(e){ e.stopPropagation(); toggleFav(it); });
    var go=el('button','act-btn go','상세 →'); go.type='button'; go.addEventListener('click', function(){ openDetail(it); });
    acts.appendChild(favB); acts.appendChild(go); art.appendChild(acts);
    return art;
  }
  function render(reset){ if(reset){ listEl.textContent=''; shown=0; }
    var frag=document.createDocumentFragment(), end=Math.min(shown+PAGE, VIEW.length);
    for(var i=shown;i<end;i++) frag.appendChild(card(VIEW[i]));
    listEl.appendChild(frag); shown=end;
    if(window.AStore) AStore.syncFavButtons(listEl);
    if(shown<VIEW.length){ moreEl.style.display='block'; moreEl.textContent='더 보기 ('+(VIEW.length-shown).toLocaleString('ko-KR')+'곳 남음)'; } else moreEl.style.display='none';
    if(!VIEW.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display=VIEW.length?'none':'flex'; }
  function chipStates(){ document.querySelectorAll('.fbtn').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-est')===state.est); });
    document.querySelectorAll('.schip').forEach(function(b){ var k=b.getAttribute('data-smart'); b.classList.toggle('active', !!state.smart[k]); b.setAttribute('aria-pressed', state.smart[k]?'true':'false'); });
    if(sortEl.value!==state.sort) sortEl.value=state.sort; resetEl.hidden=!(state.q||state.est!=='ALL'||Object.keys(state.smart).some(function(k){return state.smart[k];})); }
  function syncUrl(){ var p=new URLSearchParams(); if(state.q)p.set('q',state.q); if(state.est!=='ALL')p.set('est',state.est);
    var sm=Object.keys(state.smart).filter(function(k){return state.smart[k];}); if(sm.length)p.set('smart',sm.join(','));
    if(state.sort!=='name')p.set('sort',state.sort); var qs=p.toString(); try{ history.replaceState(null,'', location.pathname+(qs?'?'+qs:'')+(location.hash||'')); }catch(e){} }
  function apply(reset){ VIEW=sortList(ITEMS.filter(match)); if(reset!==false) render(true); countEl.textContent=VIEW.length.toLocaleString('ko-KR'); chipStates(); syncUrl(); }
  function loadFromUrl(){ var p=new URLSearchParams(location.search); if(p.get('q')){ state.q=p.get('q'); qEl.value=state.q; } if(p.get('est')) state.est=p.get('est'); if(p.get('smart')) p.get('smart').split(',').forEach(function(k){ if(k) state.smart[k]=true; }); if(p.get('sort')) state.sort=p.get('sort'); }
  function row(lab, v){ return '<tr><th>'+lab+'</th><td>'+v+'</td></tr>'; }
  function openDetail(it){
    cur=it; var dlg=$('#detail'); $('#dName').textContent=it.n;
    var b=$('#dBadges'); b.textContent=''; b.appendChild(el('span','badge '+(EST_CLS[estGroup(it)]||'k-etc'), it.est||'유치원')); if(it.est&&it.est.indexOf('병설')>=0) b.appendChild(el('span','badge ghost','병설')); if(it.est&&it.est.indexOf('단설')>=0) b.appendChild(el('span','badge ghost','단설'));
    if(it.sz) b.appendChild(el('span','badge sz'+(it.sz.cy==='Y'?'':' no'), szBadge(it.sz)));
    renderSafety(it);
    var rows=[['설립유형', it.est||'-'],['운영시간', it.o||'-'],['주소', it.a||'-'],['전화', it.t||'미등록'],['홈페이지', it.h||'-'],['관할 교육청', it.of||'-'],['교육지원청', it.so||'-'],['개원일', it.od?ymdDisp(it.od):'-'],['설립일', it.ed?ymdDisp(it.ed):'-'],['원장', it.rp||'-'],['공시차수', it.pb||'-']];
    var info=$('#dInfo'); info.textContent=''; rows.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',r[1])); info.appendChild(tr); });
    var lab=['만3세','만4세','만5세','혼합','특수'], tb=$('#dClass'); tb.textContent='';
    var hr=document.createElement('tr'); ['구분','학급 수','원아 수','모집정원'].forEach(function(h){ hr.appendChild(el('th','',h)); }); tb.appendChild(hr);
    for(var i=0;i<5;i++){ var tr=document.createElement('tr'); tr.appendChild(el('td','',lab[i])); tr.appendChild(el('td','',String((it.cl||[])[i]||0)+'개')); tr.appendChild(el('td','',Number((it.pp||[])[i]||0).toLocaleString('ko-KR')+'명')); tr.appendChild(el('td','',Number((it.rec||[])[i]||0).toLocaleString('ko-KR')+'명')); tb.appendChild(tr); }
    var tr2=document.createElement('tr'); tr2.appendChild(el('td','','합계')); tr2.appendChild(el('td','',clTotal(it)+'개')); tr2.appendChild(el('td','',ppTotal(it).toLocaleString('ko-KR')+'명')); tr2.appendChild(el('td','',Number(it.prm||0).toLocaleString('ko-KR')+'명')); tb.appendChild(tr2);
    var extra=$('#dExtra'); extra.textContent='';
    var ex=[['정원 대비 원아', fillRate(it)+'%'],['통학차량', (it.bu&&it.bu.y==='Y'?('운행 '+(it.bu.op||0)+'대'):'미운행')],['방과후 과정', (it.af? ('방과후 '+(it.af.pm||0)+'학급 '+(it.af.pp||0)+'명'+(it.af.t?(' ('+it.af.t+')'):'')) : '-')],['교직원', (it.tc? ('전체 '+(it.tc.all||0)+'명 (일반 '+(it.tc.gn||0)+' · 특수 '+(it.tc.sp||0)+')') : '-')],['급식', (it.ml&&it.ml.k? ((it.ml.way||'')+' · 급식 '+(it.ml.k||0)+'명'+(it.ml.c?(' · 조리원 '+it.ml.c+'명'):'')) : '-')]];
    ex.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',r[1])); extra.appendChild(tr); });
    var tel=$('#dTel'); if(it.t){ tel.style.display='inline-flex'; tel.href='tel:'+it.t.replace(/[^\d+]/g,''); tel.textContent='📞 '+it.t; } else tel.style.display='none';
    var home=$('#dHome'); if(it.h){ home.style.display='inline-flex'; home.href=it.h; } else home.style.display='none';
    var qq=encodeURIComponent((it.n+' '+(it.a||'')).trim()); $('#dMapN').href='https://map.naver.com/p/search/'+qq; $('#dMapK').href='https://map.kakao.com/link/search/'+qq;
    var dfav=$('#dFav'); if(dfav){ dfav.setAttribute('data-fav-toggle', it.i); dfav.setAttribute('data-fav-type', FAV_TYPE); dfav.setAttribute('data-fav-off','☆ 찜하기'); if(window.AStore) AStore.syncFavButtons(dlg); }
    if(dlg.showModal){ if(!dlg.open) dlg.showModal(); } else dlg.setAttribute('open','');
    try{ history.replaceState(null,'', location.pathname+location.search+'#'+encodeURIComponent(it.i)); }catch(e){}
  }
  function closeDetail(){ var dlg=$('#detail'); if(dlg.open) dlg.close(); try{ history.replaceState(null,'', location.pathname+location.search); }catch(e){} }
  function openByHash(){ var h=decodeURIComponent((location.hash||'').slice(1)); if(!h) return false; for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===h){ openDetail(ITEMS[i]); return true; } return false; }
  window.AOpenDetailById=function(id){ for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===String(id)){ openDetail(ITEMS[i]); return true; } return false; };
  function wire(){
    qEl.addEventListener('input', function(){ state.q=qEl.value.trim(); apply(); });
    sortEl.addEventListener('change', function(){ state.sort=sortEl.value; apply(); });
    document.querySelectorAll('.fbtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.est=btn.getAttribute('data-est'); apply(); }); });
    document.querySelectorAll('.schip').forEach(function(btn){ btn.addEventListener('click', function(){ var k=btn.getAttribute('data-smart'); state.smart[k]=!state.smart[k]; apply(); }); });
    resetEl.addEventListener('click', function(){ state.q=''; state.est='ALL'; state.smart={}; state.sort='name'; qEl.value=''; apply(); });
    moreEl.addEventListener('click', function(){ render(false); });
    $('#dClose').addEventListener('click', closeDetail);
    $('#dFav').addEventListener('click', function(){ if(cur) toggleFav(cur); });
    var dlg=$('#detail'); dlg.addEventListener('click', function(e){ if(e.target===dlg) closeDetail(); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&dlg.open) closeDetail(); });
    window.addEventListener('hashchange', openByHash);
    window.addEventListener('ageo', function(){ if(shown) apply(); });
    bindClear();
  }
  function init(){ wire(); fetch('/data/kids/'+encodeURIComponent(CFG.slug)+'.json').then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(d){ ITEMS=d.items||[]; ITEMS.forEach(function(it){ it._hay=hay(it); }); if(skelEl) skelEl.style.display='none'; loadFromUrl(); apply(); openByHash(); }).catch(function(err){ if(skelEl) skelEl.style.display='none'; var le=$('#loading'); if(le){ le.style.display='block'; le.textContent='유치원 목록을 불러오지 못했습니다. ('+err.message+')'; } }); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def build_kids(coords, ordered_slugs, today) -> dict:
    rows = _load(ROOT / "data" / "kinder.json", []) or []
    for d in (KIDS_DIR, D_KIDS):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    by_slug = defaultdict(list)
    for r in rows:
        if r.get("slug") in coords:
            by_slug[r["slug"]].append(r)
    zones_by = _safety_zones_by_slug()
    stats = {s: {"count": len(by_slug.get(s, []))} for s in ordered_slugs}
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        sido, sigungu = slug.split("-", 1)
        zm = _ZoneMatcher(zones_by.get(slug, []))
        items = []
        for r in arr:
            rec = {"i": r["id"], "n": r["name"], "est": r["est"], "a": r["addr"], "t": r["tel"], "h": r["home"], "o": r["opertime"],
                   "ed": r["edate"], "od": r["odate"], "cl": r["cl"], "pp": r["pp"], "rec": r["rec"], "prm": r["prm"],
                   "lat": r["lat"], "lng": r["lng"], "pb": r["pbnt"], "bu": r["bus"], "af": r["aft"], "tc": r["tch"], "ml": r["meal"],
                   "of": r["office"], "so": r["suboffice"], "rp": r["rppn"]}
            sz = zm.match_kinder(r["name"], r.get("lat"), r.get("lng"))
            if sz:
                rec["sz"] = sz
            items.append(rec)
        stats[slug]["withZone"] = sum(1 for x in items if x.get("sz"))
        payload = {"slug": slug, "sido": sido, "sigungu": sigungu, "count": len(items), "updated": today, "items": items}
        (D_KIDS / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # 2026-12-31 SEO — 정적 시설 이름 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
        ssr_rows = [(x["n"], x["i"], " · ".join(v for v in [x.get("est") or "", x.get("a") or ""] if v)) for x in items]
        ssr_block, empty_html = base.ssr_region_block("kids", slug, sigungu, "유치원", ssr_rows,
                                                      "조건에 맞는 유치원이 없습니다.", "검색어나 필터를 바꿔 보세요.")

        est = Counter(("국립" if "국립" in r["est"] else ("공립" if "공립" in r["est"] else ("사립" if "사립" in r["est"] else "기타"))) for r in arr)
        prm = sum(r["prm"] for r in arr)
        pp = sum(sum(r["pp"]) for r in arr)
        bus = sum(1 for r in arr if r["bus"]["y"] == "Y")
        aft = sum(1 for r in arr if (r["aft"]["pm"] + r["aft"]["in"]) > 0)
        est_btns = [f'<button type="button" class="fbtn active" data-est="ALL">전체 <small>{len(arr):,}</small></button>',
                    f'<button type="button" class="fbtn" data-est="공립">공립 <small>{est.get("공립", 0):,}</small></button>',
                    f'<button type="button" class="fbtn" data-est="병설">병설 <small>{sum(1 for r in arr if "병설" in r["est"]):,}</small></button>',
                    f'<button type="button" class="fbtn" data-est="단설">단설 <small>{sum(1 for r in arr if "단설" in r["est"]):,}</small></button>',
                    f'<button type="button" class="fbtn" data-est="사립">사립 <small>{est.get("사립", 0):,}</small></button>']
        if est.get("국립"):
            est_btns.append(f'<button type="button" class="fbtn" data-est="국립">국립 <small>{est.get("국립", 0):,}</small></button>')
        related = _regions_related(slug, sido, ordered_slugs, stats, "/kids/", lambda d: f'{d["count"]:,}곳', coords)
        h1 = f"{sigungu} 유치원 현황"
        summary = ((f"{E(sido)} {E(sigungu)}에는 유치원이 {len(arr):,}곳 있습니다 (공립 {est.get('공립', 0):,} · 사립 {est.get('사립', 0):,} · 국립 {est.get('국립', 0):,}). "
                    f"인가정원은 {prm:,}명, 원아는 {pp:,}명이며, 통학차량 운행 {bus:,}곳 · 방과후 과정 운영 {aft:,}곳입니다."
                    + (f" 어린이보호구역(스쿨존)과 연결된 유치원은 {stats[slug].get('withZone', 0):,}곳으로, 카드에서 🚸 안전 배지와 CCTV 설치 대수를 바로 볼 수 있습니다." if stats[slug].get("withZone") else "")) if arr else
                   f"{E(sido)} {E(sigungu)}에는 등록된 유치원이 없습니다. 다른 지역을 선택해 주세요.")
        title = f"{h1} (유치원 {len(arr):,}곳) | {BRAND}"
        desc = f"{sido} {sigungu} 유치원 {len(arr):,}곳의 설립유형·정원·원아 수·통학차량·방과후 과정·급식 운영 현황을 비교하세요. 유치원알리미 공시정보 기준."
        cfg = json.dumps({"slug": slug, "sido": sido, "sigungu": sigungu}, ensure_ascii=False)
        crumbs = [("홈", "/"), ("유치원", "/kids/"), (sigungu, "")]
        body = (
            base.top_html(crumbs, active="kids", tab="kids", loc_region=slug, today=today, loc_base="/kids/", loc_text="유치원 보기")
            + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">유치원 {len(arr):,}곳 · 정원 {prm:,}명 · 원아 {pp:,}명</span></h1>
  <p class="summary">{summary}</p>
</header>
<div class="kpis">
  <div class="kpi"><div class="num">{len(arr):,}</div><div class="lbl">전체 유치원</div></div>
  <div class="kpi"><div class="num">{est.get('공립', 0):,} · {est.get('사립', 0):,}</div><div class="lbl">공립 · 사립 (국립 {est.get('국립', 0)})</div></div>
  <div class="kpi"><div class="num">{pp:,}</div><div class="lbl">전체 원아 수 (정원 {prm:,}명)</div></div>
  <div class="kpi"><div class="num">{bus:,} · {aft:,}</div><div class="lbl">통학차량 · 방과후 과정 운영</div></div>
</div>
<section class="controls card" aria-label="유치원 검색과 필터">
  <div class="csearch"><span class="bs-ic">{base.SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="유치원명·동네 검색 (예: 예쁜유치원, 병설)" autocomplete="off" aria-label="유치원명·동네 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <select id="sort" aria-label="정렬"><option value="name">이름순</option><option value="dist">📍 내 위치 가까운 순</option><option value="cap">정원 많은순</option><option value="pp">원아 많은순</option><option value="fill">충원율 높은순</option></select>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="설립유형 필터"><span class="chip-l">설립유형</span>{''.join(est_btns)}</div>
  <div class="chiprow" role="group" aria-label="운영 조건 필터"><span class="chip-l">운영 조건</span>
    <button type="button" class="schip" data-smart="bus" aria-pressed="false">통학차량 운행</button>
    <button type="button" class="schip" data-smart="aft" aria-pressed="false">방과후 과정</button>
    <button type="button" class="schip" data-smart="sp" aria-pressed="false">특수학급</button>
    <button type="button" class="schip" data-smart="meal" aria-pressed="false">급식 운영</button>
  </div>
</section>
<div class="result-bar"><span>유치원 <strong id="resultCount">{len(arr):,}</strong>곳</span><span class="note" id="activeFilters">유치원알리미 공시정보 기준 · 충원율 = 원아 ÷ 인가정원</span></div>
<div class="loading" id="loading" style="display:none"></div>
{ssr_block}
<div class="list" id="skeleton" aria-hidden="true">{base.skeleton_cards(6)}</div>
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
<section class="card" aria-label="유치원 공시정보 안내">
  <h2 style="margin-top:0">유치원 공시정보 읽는 법</h2>
  <details class="guide"><summary>정원·원아·충원율·통학차량 안내 <span>펼쳐 보기</span></summary>
    <ul>
      <li><b>인가정원</b>은 교육청이 유치원에 허가한 최대 원아 수이고, <b>원아 수</b>는 공시 시점의 재원 원아 수입니다. 충원율은 원아 ÷ 인가정원입니다.</li>
      <li><b>공립(단설)</b>은 공립유치원 단독 시설, <b>공립(병설)</b>은 초등학교에 함께 있는 공립유치원입니다.</li>
      <li><b>방과후 과정</b>은 정규 교육과정 이후 돌봄·교육을 제공하는 과정의 학급 수와 원아 수입니다.</li>
      <li>공시 차수(예: 20262)는 해당 학년도 공시 시점이며 유치원 사정에 따라 달라질 수 있습니다.</li>
      <li><b>🚸 어린이보호구역(스쿨존)</b>: 전국어린이보호구역표준데이터에서 같은 시·군·구의 스쿨존을 이름으로 맞추고, 이름이 다르면 유치원 좌표 반경 150m 이내 여부(사립·병설유치원 포함)로 연결했습니다.</li>
    </ul>
  </details>
  <div class="tab-cta"><a href="/safety/{slug}.html">🚸 {E(sigungu)} 어린이보호구역·CCTV 전체 보기</a></div>
</section>
{related}
<p class="note" style="margin-top:22px;">* 유치원 기본현황·학급·원아·통학차량·방과후·교직원·급식 정보는 유치원알리미 공시정보 공개 API 기준입니다. 실제 모집·운영은 유치원에 직접 확인해 주세요.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-tools"><button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button></div>
    <div class="dlg-section-t">연령별 학급·원아 현황</div>
    <table class="tbl" id="dClass"></table>
    <div class="dlg-section-t">운영 현황</div>
    <table class="tbl" id="dExtra"></table>
    <div class="dlg-section-t" id="dSafetyTitle" style="display:none">🚸 어린이보호구역 · CCTV 안전 정보</div>
    <div id="dSafety" style="display:none"></div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn teal" id="dTel" href="#">📞 전화 걸기</a>
      <a class="btn ghost" id="dHome" target="_blank" rel="noopener">🏠 홈페이지</a>
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
    </div>
    <p class="dlg-note">* 유치원알리미 공시정보 기준입니다. 원아 수·학급 수는 공시 시점에 따라 달라질 수 있습니다.</p>
  </div>
</dialog>
<script>window.__KIDS__ = {cfg};</script>
<script>{KIDS_JS}</script>
"""
            + base.footer_html(today, active="kids")
        )
        ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "유치원", "item": f"{SITE}/kids/"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE}/kids/{slug}.html"}]}
        (KIDS_DIR / f"{slug}.html").write_text(base.page_shell(title, desc, f"{SITE}/kids/{slug}.html", body, json_ld=ld), encoding="utf-8")

    reg_rows = []
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        c = coords[slug]
        sido, sigungu = slug.split("-", 1)
        reg_rows.append({"slug": slug, "sido": sido, "sigungu": sigungu, "n": len(arr),
                         "pub": sum(1 for r in arr if "공립" in r["est"]), "pri": sum(1 for r in arr if "사립" in r["est"]),
                         "prm": sum(r["prm"] for r in arr), "pp": sum(sum(r["pp"]) for r in arr),
                         "lat": c["lat"], "lng": c["lng"]})
    (DATA / "kids_index.json").write_text(json.dumps({"v": 1, "generated": today, "total": len(rows), "regions": reg_rows},
                                                     ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    counts = {r["slug"]: r["n"] for r in reg_rows}
    est_all = Counter(("국립" if "국립" in r["est"] else ("공립" if "공립" in r["est"] else "사립")) for r in rows)
    pp_all = sum(sum(r["pp"]) for r in rows)
    prm_all = sum(r["prm"] for r in rows)
    bus_all = sum(1 for r in rows if r["bus"]["y"] == "Y")
    aft_all = sum(1 for r in rows if (r["aft"]["pm"] + r["aft"]["in"]) > 0)
    hero = (f'<p class="eyebrow">전국 유치원 공시정보 아카이브 · 유치원알리미 기준</p>'
            f'<h1>우리 동네 유치원,<br>정원·원아·통학차량 한눈에</h1>'
            f'<p class="lead">전국 <b class="num">{len(rows):,}곳</b> 유치원의 설립유형(공립·사립·병설·단설), 학급·정원·원아 수, 통학차량·방과후 과정·급식·교직원 현황을 시·군·구별로 비교하세요. 내 위치 기준 가까운 순으로 찾을 수 있습니다.</p>'
            f'<div class="quick-stats num"><span>전국 유치원 <b>{len(rows):,}</b>곳</span><span>공립 <b>{est_all.get("공립", 0):,}</b> · 사립 <b>{est_all.get("사립", 0):,}</b></span>'
            f'<span>인가정원 <b>{prm_all:,}</b>명 · 원아 <b>{pp_all:,}</b>명</span><span>통학차량 <b>{bus_all:,}</b>곳 · 방과후 <b>{aft_all:,}</b>곳</span></div>'
            f'<div class="tab-cta"><a href="/kids/{base.region_slug("전라남도", "목포시")}.html">📍 목포시 유치원 보기</a></div>')
    faq = [
        ("유치원 정보는 어디서 가져오나요?", "<p>교육부 유치원알리미(e-childschoolinfo.moe.go.kr)가 공개하는 <b>유치원 공시정보 Open API</b>에서 기본현황·통학차량·방과후 과정·교직원·급식 운영 현황을 받아 정리했습니다.</p>"),
        ("공립(병설)과 공립(단설)은 무엇이 다른가요?", "<p><b>단설</b>은 유치원 단독 시설, <b>병설</b>은 초등학교에 함께 설치된 공립유치원입니다. 병설유치원은 초등학교의 급식·시설을 함께 쓰는 경우가 많습니다.</p>"),
        ("충원율은 어떻게 계산하나요?", "<p>원아 수를 인가정원으로 나눈 비율입니다. 100%를 넘으면 정원보다 원아가 많은 것이고, 낮을수록 빈 자리가 많다는 뜻입니다.</p>"),
    ]
    sources = [
        "<strong>유치원 공시정보:</strong> 교육부 유치원알리미 (e-childschoolinfo.moe.go.kr) Open API — 기본현황 · 통학차량 · 방과후 과정 · 교직원 · 급식운영",
        "<strong>수록:</strong> 전국 유치원 " + f"{len(rows):,}" + "곳 (시·군·구 230개 지역)",
        "데이터 기준일: " + E(today) + " · 문의: " + E(base.CONTACT_EMAIL),
    ]
    html_text = _index_page(
        tab_key="kids", tab_name="유치원", basepath="/kids/", label="유치원",
        hero_html=hero, body_extra=base.ad_slot("Google AdSense 광고 영역 (유치원 메인)"), counts=counts, ordered_slugs=ordered_slugs, coords=coords,
        fn_count=lambda s: f'{counts.get(s, 0):,}곳', today=today, faq=faq, sources=sources,
        index_path="/data/kids_index.json",
        title=f"유치원 | {BRAND}",
        desc=f"전국 유치원 {len(rows):,}곳의 설립유형·정원·원아 수·통학차량·방과후 과정·급식 현황을 시·군·구별로 비교하세요.",
    )
    (KIDS_DIR / "index.html").write_text(html_text, encoding="utf-8")
    return {"stats": stats, "reg_rows": reg_rows}


# ---------------------------------------------------------------------------
# /library/ — 도서관·열람실
# ---------------------------------------------------------------------------
LIB_JS = COMMON_JS + r"""
(function(){
  var CFG = window.__LIB__ || {};
  var ITEMS=[], VIEW=[], shown=0, PAGE=30, cur=null;
  var state={ q:"", type:"ALL", smart:{}, sort:"name" };
  var $ = function(s){ return document.querySelector(s); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["library"] || "";
  var TYPE_CLS={ "공공도서관":"k-lib", "작은도서관":"k-elem", "어린이도서관":"k-kids" };
  var FAV_TYPE = "library";
  function favSnap(it){ return { k:FAV_TYPE, id:it.idx, name:it.n, cat:group(it.tp)||it.tp||"도서관", type:(it.tp&&it.tp!==group(it.tp))?it.tp:"", meta:"평일 "+(hours(it)||"-")+" · 열람석 "+Number(it.se||0).toLocaleString('ko-KR')+"석 · 장서 "+Number(it.bk||0).toLocaleString('ko-KR')+"권", addr:it.a||"", phone:it.t||"", href:location.pathname+"#"+encodeURIComponent(it.idx), label:(CFG.sido||"")+" "+(CFG.sigungu||"") }; }
  function toggleFav(it){ if(window.AStore) AStore.toggleFav(favSnap(it)); }
  var listEl=$("#list"), moreEl=$("#more"), emptyEl=$("#empty"), skelEl=$("#skeleton"), countEl=$("#resultCount"), qEl=$("#q"), sortEl=$("#sort"), resetEl=$("#resetBtn"), afEl=$("#activeFilters");
  function group(t){ t=t||""; if(t.indexOf("공공")>=0) return "공공도서관"; if(t.indexOf("작은")>=0) return "작은도서관"; if(t.indexOf("어린이")>=0) return "어린이도서관"; return "기타"; }
  function hm(s){ if(!s) return ""; var m=/^(\d{1,2}):?(\d{2})?$/.exec(s); if(!m) return s; return (m[1].length<2?('0'+m[1]):m[1])+':'+(m[2]||'00'); }
  function zt(s){ return !s || /^0{1,2}:?0{0,2}$/.test(String(s).trim()); }            // 00:00·0000·0 → 미운영(휴관)
  function range(o,c){ return (zt(o)||zt(c)) ? '' : (hm(o)+'~'+hm(c)); }
  function hours(it){ return range(it.wo,it.wc); }
  function satTxt(it){ return range(it.so,it.sc)||'휴관'; }
  function holTxt(it){ return range(it.ho,it.hc)||'휴관'; }
  /* 휴관일 문자열에서 오늘이 정기 휴관일인지 — '공휴일' 속 '일' 같은 글자에 속지 않도록 토큰으로 판별한다. */
  function closedToday(cl, d){
    if(!cl) return false;
    var dn=['일','월','화','수','목','금','토'][d.getDay()];
    var nth=Math.floor((d.getDate()-1)/7)+1;
    var lastDate=new Date(d.getFullYear(), d.getMonth()+1, 0).getDate();
    var isLast=(d.getDate()+7>lastDate);
    var parts=String(cl).split('+');
    for(var i=0;i<parts.length;i++){
      var s=parts[i].replace(/\s+/g,'');
      if(!s || /제외|공휴일|휴일|연중무휴|임시/.test(s)) continue;
      var nm=/(첫|둘째|셋째|넷째|다섯째|마지막)([일월화수목금토])요일/.exec(s);
      if(nm){
        if(nm[2]!==dn) continue;
        if(nm[1]==='마지막'){ if(isLast) return true; }
        else if(nth==={'첫':1,'둘째':2,'셋째':3,'넷째':4,'다섯째':5}[nm[1]]) return true;
        continue;
      }
      if(/째|매월|매분기|마지막/.test(s)) continue;
      var t=s.replace(/^매주/,'').replace(/요일$/,'');
      if(/^[일월화수목금토]$/.test(t) && t===dn) return true;
    }
    return false;
  }
  function status(it){
    var d=new Date(), day=d.getDay(), hh=d.getHours()*60+d.getMinutes();
    if(closedToday(it.cl||'', d)) return {cls:'closed', txt:'오늘 휴관'};
    var o,c;
    if(day===0){ o=it.ho; c=it.hc; } else if(day===6){ o=it.so; c=it.sc; } else { o=it.wo; c=it.wc; }
    if(zt(o)||zt(c)) return {cls:'closed', txt:'오늘 휴관'};
    var p=function(s){ var m=/^(\d{1,2}):?(\d{2})?$/.exec(s||''); return m? (+m[1])*60+(+(m[2]||0)) : null; };
    var a=p(o), b=p(c); if(a==null||b==null) return {cls:'closed', txt:'시간 미확인'};
    if(hh<a) return {cls:'closed', txt:'오픈 전 ('+hm(o)+')'};
    if(hh>=b) return {cls:'closed', txt:'오늘 마감'};
    return {cls:'open', txt:'지금 운영 중 (~'+hm(c)+')'};
  }
  function hay(it){ return (it.n+" "+it.a+" "+(it.tp||"")+" "+(it.og||"")).toLowerCase(); }
  function match(it){
    if(state.type==="공공도서관"||state.type==="작은도서관"||state.type==="어린이도서관"){ if(group(it.tp)!==state.type) return false; }
    if(state.type==="기타" && group(it.tp)!=="기타") return false;
    if(state.smart.sat && !(it.so&&it.sc)) return false;
    if(state.smart.seat && !(it.se>0)) return false;
    if(state.smart.loan && !(it.ln>0)) return false;
    if(state.q){ var ks=state.q.toLowerCase().split(/\s+/).filter(Boolean); for(var i=0;i<ks.length;i++) if(it._hay.indexOf(ks[i])<0) return false; }
    return true;
  }
  function sortList(arr){ var s=state.sort; var c=(s==="dist")?coords():null; if(s==="dist" && !c) s="name"; return arr.sort(function(x,y){
    if(s==="dist") return dist(x,c)-dist(y,c)||x.n.localeCompare(y.n,'ko');
    if(s==="seat") return (y.se||0)-(x.se||0)||x.n.localeCompare(y.n,'ko');
    if(s==="book") return (y.bk||0)-(x.bk||0)||x.n.localeCompare(y.n,'ko');
    return x.n.localeCompare(y.n,'ko'); }); }
  function coords(){ var G=window.AGeo; if(G){ var c=G.coords(); if(c) return {lat:c.lat, lng:c.lng}; } return null; }
  function dist(it, c){ if(!c||!it.lat||!it.lng) return 1e9; var R=6371, r=Math.PI/180, dp=(it.lat-c.lat)*r, dl=(it.lng-c.lng)*r, a=Math.sin(dp/2)*Math.sin(dp/2)+Math.cos(c.lat*r)*Math.cos(it.lat*r)*Math.sin(dl/2)*Math.sin(dl/2); return 2*R*Math.asin(Math.sqrt(a)); }
  function card(it){
    var art=el('article','ac-card'); art.setAttribute('data-id', it.idx);
    var main=el('button','ac-main'); main.type='button'; main.setAttribute('aria-label', it.n+' 상세 보기');
    var top=el('div','ac-top'), bd=el('div','ac-badges');
    bd.appendChild(el('span','badge '+(TYPE_CLS[group(it.tp)]||'k-lib'), it.tp||'도서관'));
    var st=status(it); bd.appendChild(el('span','ic-status '+st.cls, st.txt));
    var c0=coords(), distTxt=''; if(c0&&it.lat&&it.lng){ var dd0=dist(it,c0); if(dd0<1e8) distTxt='📍 '+(dd0<1?(Math.round(dd0*1000)+'m'):(dd0.toFixed(1)+'km'))+' · '; }
    top.appendChild(bd);
    top.appendChild(el('span','ac-price', '열람석 '+Number(it.se||0).toLocaleString('ko-KR')+'석'));
    main.appendChild(top);
    main.appendChild(el('div','ac-name', it.n));
    main.appendChild(el('div','ac-meta', distTxt+'평일 '+(hours(it)||'-')+' · 토 '+satTxt(it)+' · 장서 '+Number(it.bk||0).toLocaleString('ko-KR')+'권'));
    main.appendChild(el('div','ac-addr', it.a||''));
    if(it.cl) main.appendChild(el('div','ic-line','휴관일: '+it.cl));
    main.addEventListener('click', function(){ openDetail(it); });
    art.appendChild(main);
    var acts=el('div','ac-acts');
    var favB=el('button','act-btn fav'); favB.type='button'; favB.setAttribute('data-fav-toggle', it.idx); favB.setAttribute('data-fav-type', FAV_TYPE); favB.setAttribute('aria-pressed','false'); favB.textContent='☆ 찜';
    favB.addEventListener('click', function(e){ e.stopPropagation(); toggleFav(it); });
    acts.appendChild(favB);
    if(it.t){ var tel=el('a','act-btn','📞 '+it.t); tel.href='tel:'+it.t.replace(/[^\d+]/g,''); acts.appendChild(tel); }
    var go=el('button','act-btn go','상세 →'); go.type='button'; go.addEventListener('click', function(){ openDetail(it); }); acts.appendChild(go);
    art.appendChild(acts);
    return art;
  }
  function render(reset){ if(reset){ listEl.textContent=''; shown=0; }
    var frag=document.createDocumentFragment(), end=Math.min(shown+PAGE, VIEW.length);
    for(var i=shown;i<end;i++) frag.appendChild(card(VIEW[i]));
    listEl.appendChild(frag); shown=end;
    if(window.AStore) AStore.syncFavButtons(listEl);
    if(shown<VIEW.length){ moreEl.style.display='block'; moreEl.textContent='더 보기 ('+(VIEW.length-shown).toLocaleString('ko-KR')+'곳 남음)'; } else moreEl.style.display='none';
    if(!VIEW.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display=VIEW.length?'none':'flex'; }
  function chipStates(){ document.querySelectorAll('.fbtn').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-type')===state.type); });
    document.querySelectorAll('.schip').forEach(function(b){ var k=b.getAttribute('data-smart'); b.classList.toggle('active', !!state.smart[k]); b.setAttribute('aria-pressed', state.smart[k]?'true':'false'); });
    if(sortEl.value!==state.sort) sortEl.value=state.sort; resetEl.hidden=!(state.q||state.type!=='ALL'||Object.keys(state.smart).some(function(k){return state.smart[k];})); }
  function syncUrl(){ var p=new URLSearchParams(); if(state.q)p.set('q',state.q); if(state.type!=='ALL')p.set('type',state.type);
    var sm=Object.keys(state.smart).filter(function(k){return state.smart[k];}); if(sm.length)p.set('smart',sm.join(','));
    if(state.sort!=='name')p.set('sort',state.sort); var qs=p.toString(); try{ history.replaceState(null,'', location.pathname+(qs?'?'+qs:'')+(location.hash||'')); }catch(e){} }
  function apply(reset){ VIEW=sortList(ITEMS.filter(match)); if(reset!==false) render(true); countEl.textContent=VIEW.length.toLocaleString('ko-KR'); chipStates(); syncUrl(); }
  function loadFromUrl(){ var p=new URLSearchParams(location.search); if(p.get('q')){ state.q=p.get('q'); qEl.value=state.q; } if(p.get('type')) state.type=p.get('type'); if(p.get('smart')) p.get('smart').split(',').forEach(function(k){ if(k) state.smart[k]=true; }); if(p.get('sort')) state.sort=p.get('sort'); }
  function openDetail(it){
    cur=it; var dlg=$('#detail'); $('#dName').textContent=it.n;
    var b=$('#dBadges'); b.textContent=''; b.appendChild(el('span','badge '+(TYPE_CLS[group(it.tp)]||'k-lib'), it.tp||'도서관'));
    var st=status(it); b.appendChild(el('span','ic-status '+st.cls, st.txt));
    var info=$('#dInfo'); info.textContent='';
    var rows=[['도서관 유형', it.tp||'-'],['주소', it.a||'-'],['전화', it.t||'미등록'],['홈페이지', it.h||'-'],['운영기관', it.og||'-'],
      ['평일 운영', hours(it)||'-'],['토요일 운영', satTxt(it)],['공휴일 운영', holTxt(it)],
      ['휴관일', it.cl||'-'],['열람좌석', Number(it.se||0).toLocaleString('ko-KR')+'석'],['장서(도서)', Number(it.bk||0).toLocaleString('ko-KR')+'권'],
      ['연속간행물', Number(it.sr||0).toLocaleString('ko-KR')+'종'],['비도서', Number(it.nb||0).toLocaleString('ko-KR')+'점'],
      ['대출 가능', (it.ln?it.ln+'권 · '+it.ld+'일':'-')],['데이터 기준일', it.rf||'-']];
    rows.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',r[1])); info.appendChild(tr); });
    var tel=$('#dTel'); if(it.t){ tel.style.display='inline-flex'; tel.href='tel:'+it.t.replace(/[^\d+]/g,''); tel.textContent='📞 '+it.t; } else tel.style.display='none';
    var home=$('#dHome'); if(it.h){ home.style.display='inline-flex'; home.href=it.h; } else home.style.display='none';
    var qq=encodeURIComponent((it.n+' '+(it.a||'')).trim()); $('#dMapN').href='https://map.naver.com/p/search/'+qq; $('#dMapK').href='https://map.kakao.com/link/search/'+qq;
    var dfav=$('#dFav'); if(dfav){ dfav.setAttribute('data-fav-toggle', it.idx); dfav.setAttribute('data-fav-type', FAV_TYPE); dfav.setAttribute('data-fav-off','☆ 찜하기'); if(window.AStore) AStore.syncFavButtons(dlg); }
    if(dlg.showModal){ if(!dlg.open) dlg.showModal(); } else dlg.setAttribute('open','');
    try{ history.replaceState(null,'', location.pathname+location.search+'#'+encodeURIComponent(it.idx)); }catch(e){}
  }
  function closeDetail(){ var dlg=$('#detail'); if(dlg.open) dlg.close(); try{ history.replaceState(null,'', location.pathname+location.search); }catch(e){} }
  function openByHash(){ var h=decodeURIComponent((location.hash||'').slice(1)); if(!h) return false; for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].idx)===h){ openDetail(ITEMS[i]); return true; } return false; }
  window.AOpenDetailById=function(id){ for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].idx)===String(id)){ openDetail(ITEMS[i]); return true; } return false; };
  function wire(){
    qEl.addEventListener('input', function(){ state.q=qEl.value.trim(); apply(); });
    sortEl.addEventListener('change', function(){ state.sort=sortEl.value; apply(); });
    document.querySelectorAll('.fbtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.type=btn.getAttribute('data-type'); apply(); }); });
    document.querySelectorAll('.schip').forEach(function(btn){ btn.addEventListener('click', function(){ var k=btn.getAttribute('data-smart'); state.smart[k]=!state.smart[k]; apply(); }); });
    resetEl.addEventListener('click', function(){ state.q=''; state.type='ALL'; state.smart={}; state.sort='name'; qEl.value=''; apply(); });
    moreEl.addEventListener('click', function(){ render(false); });
    $('#dClose').addEventListener('click', closeDetail);
    $('#dFav').addEventListener('click', function(){ if(cur) toggleFav(cur); });
    var dlg=$('#detail'); dlg.addEventListener('click', function(e){ if(e.target===dlg) closeDetail(); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&dlg.open) closeDetail(); });
    window.addEventListener('hashchange', openByHash);
    window.addEventListener('ageo', function(){ if(shown) apply(); });
    bindClear();
  }
  function init(){ wire(); fetch('/data/library/'+encodeURIComponent(CFG.slug)+'.json').then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(d){ ITEMS=d.items||[]; ITEMS.forEach(function(it){ it._hay=hay(it); }); if(skelEl) skelEl.style.display='none'; loadFromUrl(); apply(); openByHash(); }).catch(function(err){ if(skelEl) skelEl.style.display='none'; var le=$('#loading'); if(le){ le.style.display='block'; le.textContent='도서관 목록을 불러오지 못했습니다. ('+err.message+')'; } }); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def build_library(coords, ordered_slugs, today) -> dict:
    rows = _load(ROOT / "data" / "library.json", []) or []
    for d in (LIB_DIR, D_LIB):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    by_slug = defaultdict(list)
    for r in rows:
        if r.get("slug") in coords:
            by_slug[r["slug"]].append(r)
    stats = {s: {"count": len(by_slug.get(s, []))} for s in ordered_slugs}
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        sido, sigungu = slug.split("-", 1)
        items = [{"idx": i, "n": r["name"], "tp": r["type"], "cl": r["close"], "wo": r["wkO"], "wc": r["wkC"], "so": r["satO"], "sc": r["satC"],
                  "ho": r["holO"], "hc": r["holC"], "se": r["seats"], "bk": r["books"], "sr": r["serials"], "nb": r["nonbooks"],
                  "ln": r["loanN"], "ld": r["loanDays"], "a": r["addr"], "og": r["org"], "t": r["tel"], "h": r["home"],
                  "lat": r["lat"], "lng": r["lng"], "rf": r["ref"]} for i, r in enumerate(arr)]
        payload = {"slug": slug, "sido": sido, "sigungu": sigungu, "count": len(items), "updated": today, "items": items}
        (D_LIB / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # 2026-12-31 SEO — 정적 시설 이름 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
        def _lib_meta(x):
            bits = [x.get("tp") or ""]
            if x.get("se"): bits.append(f"열람석 {x['se']:,}석")
            if x.get("a"): bits.append(x["a"])
            return " · ".join(b for b in bits if b)
        ssr_rows = [(x["n"], x["idx"], _lib_meta(x)) for x in items]
        ssr_block, empty_html = base.ssr_region_block("library", slug, sigungu, "도서관", ssr_rows,
                                                      "조건에 맞는 도서관이 없습니다.", "검색어나 필터를 바꿔 보세요.")

        g = Counter(("공공도서관" if "공공" in r["type"] else ("작은도서관" if "작은" in r["type"] else ("어린이도서관" if "어린이" in r["type"] else "기타"))) for r in arr)
        seats = sum(r["seats"] for r in arr)
        books = sum(r["books"] for r in arr)
        type_btns = [f'<button type="button" class="fbtn active" data-type="ALL">전체 <small>{len(arr):,}</small></button>']
        for tg in ("공공도서관", "작은도서관", "어린이도서관", "기타"):
            if g.get(tg):
                type_btns.append(f'<button type="button" class="fbtn" data-type="{tg}">{tg} <small>{g[tg]:,}</small></button>')
        related = _regions_related(slug, sido, ordered_slugs, stats, "/library/", lambda d: f'{d["count"]:,}곳', coords)
        h1 = f"{sigungu} 도서관·열람실"
        etc_txt = (f" · 기타(학교·전문·장애인·대학) {g.get('기타', 0):,}" if g.get('기타') else "")
        summary = (f"{E(sido)} {E(sigungu)}에는 도서관이 {len(arr):,}곳 있습니다 (공공도서관 {g.get('공공도서관', 0):,} · 작은도서관 {g.get('작은도서관', 0):,} · 어린이도서관 {g.get('어린이도서관', 0):,}{etc_txt}). "
                   f"열람좌석은 모두 {seats:,}석, 장서는 {books:,}권입니다." if arr else f"{E(sido)} {E(sigungu)}에는 등록된 도서관이 없습니다.")
        title = f"{h1} (도서관 {len(arr):,}곳) | {BRAND}"
        desc = f"{sido} {sigungu} 도서관 {len(arr):,}곳(공공·작은·어린이·기타)의 평일·주말 운영시간, 휴관일, 열람좌석 수, 장서 수, 대출 규정을 한눈에 확인하세요."
        cfg = json.dumps({"slug": slug, "sido": sido, "sigungu": sigungu}, ensure_ascii=False)
        crumbs = [("홈", "/"), ("도서관·열람실", "/library/"), (sigungu, "")]
        body = (
            base.top_html(crumbs, active="library", tab="library", loc_region=slug, today=today, loc_base="/library/", loc_text="도서관 보기")
            + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">도서관 {len(arr):,}곳 · 열람석 {seats:,}석</span></h1>
  <p class="summary">{summary}</p>
</header>
<div class="kpis">
  <div class="kpi"><div class="num">{len(arr):,}</div><div class="lbl">전체 도서관</div></div>
  <div class="kpi"><div class="num">{g.get('공공도서관', 0):,} · {g.get('작은도서관', 0):,}</div><div class="lbl">공공 · 작은도서관</div></div>
  <div class="kpi"><div class="num">{seats:,}</div><div class="lbl">열람좌석 합계</div></div>
  <div class="kpi"><div class="num">{books:,}</div><div class="lbl">장서 합계 (권)</div></div>
</div>
<section class="controls card" aria-label="도서관 검색과 필터">
  <div class="csearch"><span class="bs-ic">{base.SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="도서관명·동네 검색 (예: 목포, 작은도서관)" autocomplete="off" aria-label="도서관명·동네 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <select id="sort" aria-label="정렬"><option value="name">이름순</option><option value="dist">📍 내 위치 가까운 순</option><option value="seat">열람석 많은순</option><option value="book">장서 많은순</option></select>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="도서관 유형 필터"><span class="chip-l">유형</span>{''.join(type_btns)}</div>
  <div class="chiprow" role="group" aria-label="이용 조건 필터"><span class="chip-l">이용 조건</span>
    <button type="button" class="schip" data-smart="sat" aria-pressed="false">토요일 운영</button>
    <button type="button" class="schip" data-smart="seat" aria-pressed="false">열람석 있음</button>
    <button type="button" class="schip" data-smart="loan" aria-pressed="false">대출 가능</button>
  </div>
</section>
<div class="result-bar"><span>도서관 <strong id="resultCount">{len(arr):,}</strong>곳</span><span class="note" id="activeFilters">전국도서관표준데이터 기준 · 지금 운영 여부는 브라우저 시간 기준</span></div>
<div class="loading" id="loading" style="display:none"></div>
{ssr_block}
<div class="list" id="skeleton" aria-hidden="true">{base.skeleton_cards(6)}</div>
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
<section class="card" aria-label="도서관 이용 안내">
  <h2 style="margin-top:0">도서관 이용 안내</h2>
  <details class="guide"><summary>운영시간·휴관일·열람실 읽는 법 <span>펼쳐 보기</span></summary>
    <ul>
      <li><b>작은도서관</b>은 주민·단체가 운영하는 소규모 도서관으로, 운영시간이 짧거나 자원봉사로 운영되는 곳이 많습니다.</li>
      <li><b>휴관일</b>은 매주 쉬는 요일과 법정공휴일을 포함합니다. '지금 운영 중' 표시는 브라우저 시간 기준이므로 방문 전에 도서관에 확인하세요.</li>
      <li><b>열람좌석</b>은 시험기간에 자리가 빨리 찹니다. 시험기간이라면 공공도서관 열람실 좌석 수와 운영시간을 먼저 보세요.</li>
    </ul>
  </details>
</section>
{related}
<p class="note" style="margin-top:22px;">* 전국도서관표준데이터(공공데이터포털) 기준입니다. 운영시간·휴관일은 변경될 수 있으니 방문 전에 각 도서관에 확인해 주세요.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-tools"><button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button></div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn teal" id="dTel" href="#">📞 전화 걸기</a>
      <a class="btn ghost" id="dHome" target="_blank" rel="noopener">🏠 홈페이지</a>
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
    </div>
    <p class="dlg-note">* 전국도서관표준데이터 기준입니다. 운영시간·휴관일은 바뀔 수 있으니 확인 후 방문하세요.</p>
  </div>
</dialog>
<script>window.__LIB__ = {cfg};</script>
<script>{LIB_JS}</script>
"""
            + base.footer_html(today, active="library")
        )
        ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "도서관·열람실", "item": f"{SITE}/library/"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE}/library/{slug}.html"}]}
        (LIB_DIR / f"{slug}.html").write_text(base.page_shell(title, desc, f"{SITE}/library/{slug}.html", body, json_ld=ld), encoding="utf-8")

    reg_rows = []
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        c = coords[slug]
        sido, sigungu = slug.split("-", 1)
        reg_rows.append({"slug": slug, "sido": sido, "sigungu": sigungu, "n": len(arr),
                         "pub": sum(1 for r in arr if "공공" in r["type"]), "small": sum(1 for r in arr if "작은" in r["type"]),
                         "kid": sum(1 for r in arr if "어린이" in r["type"]), "seat": sum(r["seats"] for r in arr), "book": sum(r["books"] for r in arr),
                         "lat": c["lat"], "lng": c["lng"]})
    (DATA / "library_index.json").write_text(json.dumps({"v": 1, "generated": today, "total": len(rows), "regions": reg_rows},
                                                        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    counts = {r["slug"]: r["n"] for r in reg_rows}
    g_all = Counter(("공공도서관" if "공공" in r["type"] else ("작은도서관" if "작은" in r["type"] else ("어린이도서관" if "어린이" in r["type"] else "기타"))) for r in rows)
    seats_all = sum(r["seats"] for r in rows)
    books_all = sum(r["books"] for r in rows)
    hero = (f'<p class="eyebrow">전국 도서관·열람실 아카이브 · 전국도서관표준데이터</p>'
            f'<h1>우리 동네 도서관,<br>열람실·운영시간 한눈에</h1>'
            f'<p class="lead">전국 <b class="num">{len(rows):,}곳</b> 공공·작은·어린이도서관의 평일·토요일·공휴일 운영시간, 휴관일, 열람좌석 수, 장서 수, 대출 규정을 시·군·구별로 확인하세요. 시험기간 열람실 찾기에 좋습니다.</p>'
            f'<div class="quick-stats num"><span>전국 도서관 <b>{len(rows):,}</b>곳</span><span>공공 <b>{g_all.get("공공도서관", 0):,}</b> · 작은 <b>{g_all.get("작은도서관", 0):,}</b> · 어린이 <b>{g_all.get("어린이도서관", 0):,}</b> · 기타 <b>{g_all.get("기타", 0):,}</b></span>'
            f'<span>열람좌석 <b>{seats_all:,}</b>석</span><span>장서 <b>{books_all:,}</b>권</span></div>'
            f'<p class="note" style="margin-top:8px">기타 {g_all.get("기타", 0):,}곳은 학교·전문·장애인·대학 도서관입니다. 공공·작은·어린이도서관 합계는 {g_all.get("공공도서관", 0) + g_all.get("작은도서관", 0) + g_all.get("어린이도서관", 0):,}곳입니다.</p>'
            f'<div class="tab-cta"><a href="/library/{base.region_slug("전라남도", "목포시")}.html">📍 목포시 도서관 보기</a></div>')
    faq = [
        ("열람실 좌석이 많은 도서관은 어디서 찾나요?", "<p>지역 페이지의 정렬을 <b>열람석 많은순</b>으로 바꾸면 열람좌석이 많은 도서관부터 볼 수 있습니다. 카드의 열람석 수·평일 운영시간을 함께 확인하세요.</p>"),
        ("공공도서관과 작은도서관은 어떻게 다른가요?", "<p><b>공공도서관</b>은 지방자치단체가 운영하는 도서관으로 장서·열람석이 많고, <b>작은도서관</b>은 주민·단체가 운영하는 소규모 도서관입니다.</p>"),
        ("지금 운영 중인지 알 수 있나요?", "<p>카드의 <b>지금 운영 중</b>·<b>오늘 휴관</b> 표시는 브라우저 시간과 휴관일·운영시간을 비교해 계산합니다. 실제 운영은 도서관에 확인해 주세요.</p>"),
    ]
    sources = [
        "<strong>도서관:</strong> 전국도서관표준데이터 (공공데이터포털, 지방자치단체·교육청 제공) — 도서관명·유형·운영시간·휴관일·열람좌석·장서·대출 규정",
        "<strong>수록:</strong> 전국 도서관 " + f"{len(rows):,}" + f"곳 (시·군·구 {len(ordered_slugs)}개 지역)" + f" · 공공 {g_all.get('공공도서관', 0):,} · 작은 {g_all.get('작은도서관', 0):,} · 어린이 {g_all.get('어린이도서관', 0):,} · 기타(학교·전문·장애인·대학) {g_all.get('기타', 0):,}",
        "데이터 기준일: " + E(today) + " · 문의: " + E(base.CONTACT_EMAIL),
    ]
    html_text = _index_page(
        tab_key="library", tab_name="도서관·열람실", basepath="/library/", label="도서관",
        hero_html=hero, body_extra=base.ad_slot("Google AdSense 광고 영역 (도서관 메인)"), counts=counts, ordered_slugs=ordered_slugs, coords=coords,
        fn_count=lambda s: f'{counts.get(s, 0):,}곳', today=today, faq=faq, sources=sources,
        index_path="/data/library_index.json",
        title=f"도서관·열람실 | {BRAND}",
        desc=f"전국 도서관 {len(rows):,}곳(공공·작은·어린이·학교·전문·장애인·대학)의 운영시간·휴관일·열람좌석·장서·대출 규정을 시·군·구별로 확인하세요.",
    )
    (LIB_DIR / "index.html").write_text(html_text, encoding="utf-8")
    return {"stats": stats, "reg_rows": reg_rows}


# ---------------------------------------------------------------------------
# /care-sports/ — 체육·돌봄
# ---------------------------------------------------------------------------
CARE_JS = COMMON_JS + r"""
(function(){
  var CFG = window.__CARE__ || {};
  var ITEMS=[], VIEW=[], shown=0, PAGE=30, cur=null;
  var state={ q:"", kind:"ALL", ftype:"", sort:"name" };
  var $ = function(s){ return document.querySelector(s); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["sports"] || "";
  var KIND_CLS={ s:"k-sport", c:"k-child", t:"k-teen" };
  var KIND_NM={ s:"체육시설", c:"지역아동센터", t:"청소년수련시설" };
  var FAV_TYPE = "care";
  function favSnap(it){ var cat=KIND_NM[it.k]||"시설", typ=(it.k==="s"?(it.ft||""):(it.k==="c"?(it.op||""):(it.og||""))); return { k:FAV_TYPE, id:it.i, name:it.n, cat:cat, type:typ, meta:line(it), addr:it.a||"", phone:it.t||"", href:location.pathname+"#"+encodeURIComponent(it.i), label:(CFG.sido||"")+" "+(CFG.sigungu||"") }; }
  function toggleFav(it){ if(window.AStore) AStore.toggleFav(favSnap(it)); }
  var listEl=$("#list"), moreEl=$("#more"), emptyEl=$("#empty"), skelEl=$("#skeleton"), countEl=$("#resultCount"), qEl=$("#q"), sortEl=$("#sort"), resetEl=$("#resetBtn"), afEl=$("#activeFilters");
  function coords(){var G=window.AGeo; if(G){ var c=G.coords(); if(c) return {lat:c.lat, lng:c.lng}; } if(CFG.lat&&CFG.lng) return {lat:CFG.lat, lng:CFG.lng}; return null; }
  function dist(it, c){ if(!c||!it.lat||!it.lng) return 1e9; var R=6371, r=Math.PI/180, dp=(it.lat-c.lat)*r, dl=(it.lng-c.lng)*r, a=Math.sin(dp/2)*Math.sin(dp/2)+Math.cos(c.lat*r)*Math.cos(it.lat*r)*Math.sin(dl/2)*Math.sin(dl/2); return 2*R*Math.asin(Math.sqrt(a)); }
  function hay(it){ return (it.n+" "+(it.a||"")+" "+(it.ft||"")+" "+(it.fc||"")+" "+(it.og||"")).toLowerCase(); }
  function match(it){
    if(state.kind!=="ALL" && it.k!==state.kind) return false;
    if(state.ftype && (it.ft||"")!==state.ftype) return false;
    if(state.q){ var ks=state.q.toLowerCase().split(/\s+/).filter(Boolean); for(var i=0;i<ks.length;i++) if(it._hay.indexOf(ks[i])<0) return false; }
    return true;
  }
  function sortList(arr){ var s=state.sort, c=coords(); return arr.sort(function(x,y){
    if(s==="dist"){ var d=dist(x,c)-dist(y,c); if(Math.abs(d)>1) return d; }
    return x.n.localeCompare(y.n,'ko'); }); }
  function sub(it){ if(it.k==="s") return (it.ft||"체육시설")+(it.fc&&it.fc!==it.ft?(' · '+it.fc):''); if(it.k==="c") return (it.op||'지역아동센터')+' 운영'; return (it.og?it.og+' 운영':'청소년수련시설'); }
  function line(it){ if(it.k==="c") return '정원 '+Number(it.ca||0)+'명 · 현원 '+Number(it.nw||0)+'명 · 종사자 '+Number(it.st||0)+'명'; if(it.k==="t") return (it.mf?it.mf.slice(0,60):'청소년 수련·문화 시설'); return (it.gb||'')+(it.gf?(' · 연면적 '+Number(it.gf).toLocaleString('ko-KR')+'㎡'):''); }
  function card(it){
    var art=el('article','ac-card'); art.setAttribute('data-id', it.i);
    var main=el('button','ac-main'); main.type='button'; main.setAttribute('aria-label', it.n+' 상세 보기');
    var top=el('div','ac-top'), bd=el('div','ac-badges');
    bd.appendChild(el('span','badge '+(KIND_CLS[it.k]||'k-etc'), KIND_NM[it.k]||'시설'));
    if(it.k==="s"&&it.ft) bd.appendChild(el('span','badge ghost', it.ft));
    top.appendChild(bd);
    var c=coords(); if(c&&it.lat&&it.lng){ var dd=dist(it,c); if(dd<1e8) top.appendChild(el('span','ac-price dist', dd<1? (Math.round(dd*1000)+'m') : (dd.toFixed(1)+'km'))); }
    main.appendChild(top);
    main.appendChild(el('div','ac-name', it.n));
    main.appendChild(el('div','ac-meta', sub(it)));
    main.appendChild(el('div','ic-line', line(it)));
    main.appendChild(el('div','ac-addr', it.a||''));
    main.addEventListener('click', function(){ openDetail(it); });
    art.appendChild(main);
    var acts=el('div','ac-acts');
    var favB=el('button','act-btn fav'); favB.type='button'; favB.setAttribute('data-fav-toggle', it.i); favB.setAttribute('data-fav-type', FAV_TYPE); favB.setAttribute('aria-pressed','false'); favB.textContent='☆ 찜';
    favB.addEventListener('click', function(e){ e.stopPropagation(); toggleFav(it); });
    acts.appendChild(favB);
    if(it.t){ var tel=el('a','act-btn','📞 '+it.t); tel.href='tel:'+it.t.replace(/[^\d+]/g,''); acts.appendChild(tel); }
    var go=el('button','act-btn go','상세 →'); go.type='button'; go.addEventListener('click', function(){ openDetail(it); }); acts.appendChild(go);
    art.appendChild(acts);
    return art;
  }
  function render(reset){ if(reset){ listEl.textContent=''; shown=0; }
    var frag=document.createDocumentFragment(), end=Math.min(shown+PAGE, VIEW.length);
    for(var i=shown;i<end;i++) frag.appendChild(card(VIEW[i]));
    listEl.appendChild(frag); shown=end;
    if(window.AStore) AStore.syncFavButtons(listEl);
    if(shown<VIEW.length){ moreEl.style.display='block'; moreEl.textContent='더 보기 ('+(VIEW.length-shown).toLocaleString('ko-KR')+'곳 남음)'; } else moreEl.style.display='none';
    if(!VIEW.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display=VIEW.length?'none':'flex'; }
  function chipStates(){ document.querySelectorAll('.fbtn').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-kind')===state.kind); });
    document.querySelectorAll('.schip').forEach(function(b){ var on=(b.getAttribute('data-ftype')||'')===state.ftype; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on?'true':'false'); });
    if(sortEl.value!==state.sort) sortEl.value=state.sort; resetEl.hidden=!(state.q||state.kind!=='ALL'||state.ftype); }
  function syncUrl(){ var p=new URLSearchParams(); if(state.q)p.set('q',state.q); if(state.kind!=='ALL')p.set('kind',state.kind); if(state.ftype)p.set('ftype',state.ftype); if(state.sort!=='name')p.set('sort',state.sort);
    var qs=p.toString(); try{ history.replaceState(null,'', location.pathname+(qs?'?'+qs:'')+(location.hash||'')); }catch(e){} }
  function apply(reset){ VIEW=sortList(ITEMS.filter(match)); if(reset!==false) render(true); countEl.textContent=VIEW.length.toLocaleString('ko-KR'); chipStates(); syncUrl(); }
  function loadFromUrl(){ var p=new URLSearchParams(location.search); if(p.get('q')){ state.q=p.get('q'); qEl.value=state.q; } if(p.get('kind')) state.kind=p.get('kind'); if(p.get('ftype')) state.ftype=p.get('ftype'); if(p.get('sort')) state.sort=p.get('sort'); }
  function openDetail(it){
    cur=it; var dlg=$('#detail'); $('#dName').textContent=it.n;
    var b=$('#dBadges'); b.textContent=''; b.appendChild(el('span','badge '+(KIND_CLS[it.k]||'k-etc'), KIND_NM[it.k]||'시설'));
    var rows=[];
    if(it.k==="s"){ if(it.ft) rows.push(['시설유형(종목)', it.ft]); if(it.fc) rows.push(['업종', it.fc]); if(it.gb) rows.push(['시설구분', it.gb]); rows.push(['주소', it.a||'-']); if(it.gf) rows.push(['연면적', Number(it.gf).toLocaleString('ko-KR')+'㎡']); if(it.upd) rows.push(['갱신일', it.upd]); rows.push(['시설코드', it.i]); }
    else if(it.k==="c"){ rows=[['운영형태', it.op||'-'],['주소', it.a||'-'],['전화', it.t||'미등록'],['정원', Number(it.ca||0)+'명'],['현원', Number(it.nw||0)+'명'],['종사자', Number(it.st||0)+'명'],['면적', it.ar?(Number(it.ar).toLocaleString('ko-KR')+'㎡'):'-'],['대표자', it.rp||'-'],['기준일', it.rf||'-']]; }
    else { rows=[['주소', it.a||'-'],['전화', it.t||'미등록'],['운영단체', it.og||'-'],['운영단체 전화', it.ot||'-'],['주요시설', it.mf||'-'],['부지면적', it.pl?(Number(it.pl).toLocaleString('ko-KR')+'㎡'):'-'],['연면적', it.gf?(Number(it.gf).toLocaleString('ko-KR')+'㎡'):'-'],['직원 수', it.st?Number(it.st)+'명':'-'],['대표자', it.rp||'-'],['기준일', it.rf||'-']]; }
    var info=$('#dInfo'); info.textContent=''; rows.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',String(r[1]))); info.appendChild(tr); });
    var tel=$('#dTel'); if(it.t){ tel.style.display='inline-flex'; tel.href='tel:'+it.t.replace(/[^\d+]/g,''); tel.textContent='📞 '+it.t; } else tel.style.display='none';
    var qq=encodeURIComponent((it.n+' '+(it.a||'')).trim()); $('#dMapN').href='https://map.naver.com/p/search/'+qq; $('#dMapK').href='https://map.kakao.com/link/search/'+qq;
    var dfav=$('#dFav'); if(dfav){ dfav.setAttribute('data-fav-toggle', it.i); dfav.setAttribute('data-fav-type', FAV_TYPE); dfav.setAttribute('data-fav-off','☆ 찜하기'); if(window.AStore) AStore.syncFavButtons(dlg); }
    if(dlg.showModal){ if(!dlg.open) dlg.showModal(); } else dlg.setAttribute('open','');
    try{ history.replaceState(null,'', location.pathname+location.search+'#'+encodeURIComponent(it.i)); }catch(e){}
  }
  function closeDetail(){ var dlg=$('#detail'); if(dlg.open) dlg.close(); try{ history.replaceState(null,'', location.pathname+location.search); }catch(e){} }
  function openByHash(){ var h=decodeURIComponent((location.hash||'').slice(1)); if(!h) return false; for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===h){ openDetail(ITEMS[i]); return true; } return false; }
  window.AOpenDetailById=function(id){ for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===String(id)){ openDetail(ITEMS[i]); return true; } return false; };
  function wire(){
    qEl.addEventListener('input', function(){ state.q=qEl.value.trim(); apply(); });
    sortEl.addEventListener('change', function(){ state.sort=sortEl.value; apply(); });
    document.querySelectorAll('.fbtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.kind=btn.getAttribute('data-kind'); if(state.kind!=="s"&&state.kind!=="ALL") state.ftype=''; else if(state.kind==="ALL") {} apply(); }); });
    document.querySelectorAll('.schip').forEach(function(btn){ btn.addEventListener('click', function(){ var f=btn.getAttribute('data-ftype')||''; state.ftype = (state.ftype===f? '' : f); if(state.ftype) state.kind='s'; apply(); }); });
    resetEl.addEventListener('click', function(){ state.q=''; state.kind='ALL'; state.ftype=''; state.sort='name'; qEl.value=''; apply(); });
    moreEl.addEventListener('click', function(){ render(false); });
    $('#dClose').addEventListener('click', closeDetail);
    $('#dFav').addEventListener('click', function(){ if(cur) toggleFav(cur); });
    var dlg=$('#detail'); dlg.addEventListener('click', function(e){ if(e.target===dlg) closeDetail(); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&dlg.open) closeDetail(); });
    window.addEventListener('hashchange', openByHash);
    window.addEventListener('ageo', function(){ if(state.sort==='dist') apply(); });
    bindClear();
  }
  function init(){ wire(); fetch('/data/care/'+encodeURIComponent(CFG.slug)+'.json').then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(d){ ITEMS=d.items||[]; ITEMS.forEach(function(it){ it._hay=hay(it); }); if(skelEl) skelEl.style.display='none'; loadFromUrl(); apply(); openByHash(); }).catch(function(err){ if(skelEl) skelEl.style.display='none'; var le=$('#loading'); if(le){ le.style.display='block'; le.textContent='체육·돌봄 목록을 불러오지 못했습니다. ('+err.message+')'; } }); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def build_care(coords, ordered_slugs, today) -> dict:
    sports = _load(ROOT / "data" / "sports_facilities.json", []) or []
    child = _load(ROOT / "data" / "child_centers.json", []) or []
    teen = _load(ROOT / "data" / "teen_facilities.json", []) or []
    for d in (CARE_DIR, D_CARE):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    by_slug = defaultdict(list)
    for r in sports:
        rs = norm_slug(r.get("slug"))
        if rs in coords:
            by_slug[rs].append({"k": "s", "i": "s" + r["id"][:16], "n": r["name"], "ft": r["ftype"], "fc": r["fcob"], "gb": r["gb"],
                                       "a": r["addr"], "lat": r["lat"], "lng": r["lng"], "gf": r["gfa"], "upd": r["upd"]})
    for i, r in enumerate(child):
        if r.get("slug") in coords:
            by_slug[r["slug"]].append({"k": "c", "i": f"c{i}", "n": r["name"], "a": r["addr"], "t": r["tel"], "lat": r["lat"], "lng": r["lng"],
                                       "ca": r["cap"], "nw": r["now"], "st": r["staff"], "op": r["oper"], "rp": r["rep"], "ar": r["area"], "rf": r["ref"]})
    for i, r in enumerate(teen):
        if r.get("slug") in coords:
            by_slug[r["slug"]].append({"k": "t", "i": f"t{i}", "n": r["name"], "a": r["addr"], "t": r["tel"], "og": r["org"], "ot": r["orgTel"],
                                       "mf": r["main"], "rp": r["rep"], "pl": r["plot"], "gf": r["gfa"], "st": r["staff"], "rf": r["ref"]})

    stats = {}
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        c = Counter(x["k"] for x in arr)
        stats[slug] = {"slug": slug, "count": len(arr), "s": c.get("s", 0), "c": c.get("c", 0), "t": c.get("t", 0)}

    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        st = stats[slug]
        sido, sigungu = slug.split("-", 1)
        arr_sorted = sorted(arr, key=lambda x: ({"s": 0, "c": 1, "t": 2}.get(x["k"], 9), x["n"]))
        payload = {"slug": slug, "sido": sido, "sigungu": sigungu, "count": len(arr), "s": st["s"], "c": st["c"], "t": st["t"],
                   "lat": coords[slug]["lat"], "lng": coords[slug]["lng"], "updated": today, "items": arr_sorted}
        (D_CARE / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # 2026-12-31 SEO — 정적 시설 이름 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
        def _cs_meta(x):
            if x["k"] == "s":
                bits = [x.get("ft") or "체육시설"]
                if x.get("fc") and x.get("fc") != x.get("ft"): bits.append(x["fc"])
            elif x["k"] == "c":
                bits = ["지역아동센터"]
            else:
                bits = ["청소년수련시설"]
            if x.get("a"): bits.append(x["a"])
            return " · ".join(bits)
        ssr_rows = [(x["n"], x["i"], _cs_meta(x)) for x in arr_sorted]
        ssr_block, empty_html = base.ssr_region_block("care-sports", slug, sigungu, "체육·돌봄 시설", ssr_rows,
                                                      "조건에 맞는 시설이 없습니다.", "검색어나 필터를 바꿔 보세요.")

        ft = Counter(x["ft"] for x in arr if x["k"] == "s" and x.get("ft"))
        smart = "".join(f'<button type="button" class="schip" data-ftype="{E(k)}" aria-pressed="false">{E(k)} <small>{v:,}</small></button>' for k, v in ft.most_common(10))
        related = _regions_related(slug, sido, ordered_slugs, stats, "/care-sports/", lambda d: f'{d["count"]:,}곳', coords)
        h1 = f"{sigungu} 체육시설·돌봄"
        _C_SHORT = {"s": "체육", "c": "아동센터", "t": "청소년"}
        _C_LONG = {"s": "체육시설", "c": "지역아동센터", "t": "청소년수련시설"}
        nzc = [k for k in ("s", "c", "t") if st[k]]
        zc = [k for k in ("s", "c", "t") if not st[k]]
        h1sub = " · ".join(f"{_C_SHORT[k]} {st[k]:,}" for k in nzc) or "0곳"
        if arr:
            summary = (f"{E(sido)} {E(sigungu)}에는 " + ", ".join(f"{_C_LONG[k]} {st[k]:,}곳" for k in nzc) + "이 있습니다. "
                       "태권도·수영·당구장 같은 생활체육 시설과 방과후 돌봄 기관을 함께 찾아보세요."
                       + (f" <span class=\"note\">({"·".join(_C_LONG[k] for k in zc)}은 원본 공공데이터에 이 지역이 등재되지 않아 0곳으로 표시됩니다.)</span>" if zc else ""))
        else:
            summary = f"{E(sido)} {E(sigungu)}에는 등록된 체육·돌봄 시설이 없습니다."
        title = f"{h1} (체육·돌봄 {len(arr):,}곳) | {BRAND}"
        desc = f"{sido} {sigungu} 체육시설 {st['s']:,}곳·지역아동센터 {st['c']:,}곳·청소년수련시설 {st['t']:,}곳을 한눈에 확인하세요. 내 위치 기준 가까운 순 정렬."
        cfg = json.dumps({"slug": slug, "sido": sido, "sigungu": sigungu, "lat": coords[slug]["lat"], "lng": coords[slug]["lng"]}, ensure_ascii=False)
        crumbs = [("홈", "/"), ("체육·돌봄", "/care-sports/"), (sigungu, "")]
        body = (
            base.top_html(crumbs, active="care", tab="care", loc_region=slug, today=today, loc_base="/care-sports/", loc_text="체육·돌봄 보기")
            + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">{h1sub}</span></h1>
  <p class="summary">{summary}</p>
</header>
<div class="kpis">
  <div class="kpi"><div class="num">{len(arr):,}</div><div class="lbl">전체 시설</div></div>
  <div class="kpi"><div class="num">{st['s']:,}</div><div class="lbl">체육시설 (태권도·수영·당구장 등)</div></div>
  <div class="kpi"><div class="num">{st['c']:,}</div><div class="lbl">지역아동센터 (초등 돌봄)</div></div>
  <div class="kpi"><div class="num">{st['t']:,}</div><div class="lbl">청소년수련시설</div></div>
</div>
<section class="controls card" aria-label="체육·돌봄 검색과 필터">
  <div class="csearch"><span class="bs-ic">{base.SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="시설명·종목 검색 (예: 태권도, 수영, 아동센터)" autocomplete="off" aria-label="시설명·종목 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <select id="sort" aria-label="정렬"><option value="name">이름순</option><option value="dist">📍 내 위치 가까운 순</option></select>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="시설 구분 필터"><span class="chip-l">구분</span>
    <button type="button" class="fbtn active" data-kind="ALL">전체 <small>{len(arr):,}</small></button>
    <button type="button" class="fbtn" data-kind="s">체육시설 <small>{st['s']:,}</small></button>
    {''.join(f'<button type="button" class="fbtn" data-kind="{k}">{E(_C_LONG[k])} <small>{st[k]:,}</small></button>' for k in nzc if k != 's')}
  </div>
  <div class="chiprow" role="group" aria-label="체육 종목 필터"><span class="chip-l">종목</span>{smart}</div>
</section>
<div class="result-bar"><span>시설 <strong id="resultCount">{len(arr):,}</strong>곳</span><span class="note" id="activeFilters">전국체육시설(정상운영)·지역아동센터·청소년수련시설 공공데이터 기준</span></div>
<div class="loading" id="loading" style="display:none"></div>
{ssr_block}
<div class="list" id="skeleton" aria-hidden="true">{base.skeleton_cards(6)}</div>
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
<section class="card" aria-label="체육·돌봄 안내">
  <h2 style="margin-top:0">체육·돌봄 데이터 읽는 법</h2>
  <details class="guide"><summary>체육시설·지역아동센터·청소년수련시설 안내 <span>펼쳐 보기</span></summary>
    <ul>
      <li><b>체육시설</b>은 서울올림픽기념국민체육진흥공단이 전국 체육시설 안전 관리를 위해 관리하는 시설 정보입니다. '신고·등록'은 민간 체육시설, '공공'은 지자체·공공기관이 관리하는 시설입니다. 폐업 시설은 제외했습니다.</li>
      <li><b>지역아동센터</b>는 초등학생 방과후 돌봄을 제공하는 지역사회 시설입니다. 정원·현원·종사자 수를 확인할 수 있습니다.</li>
      <li><b>청소년수련시설</b>은 청소년 수련관·문화의집·수련원 등 청소년 활동·방과후 프로그램을 운영하는 시설입니다.</li>
      <li><b>📍 내 위치 가까운 순</b> 정렬은 브라우저 위치(허용한 경우) 또는 시·군·구 중심 좌표를 기준으로 계산합니다.</li>
    </ul>
  </details>
  <div class="tab-cta"><a href="/care/{slug}.html">🧸 {E(sigungu)} 돌봄·아동센터 전용 탭 보기</a></div>
</section>
{related}
<p class="note" style="margin-top:22px;">* 전국체육시설 정보(서울올림픽기념국민체육진흥공단)·전국지역아동센터표준데이터·전국청소년수련시설표준데이터(공공데이터포털) 기준입니다. 운영·모집 여부는 시설에 직접 확인해 주세요.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-tools"><button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button></div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn teal" id="dTel" href="#">📞 전화 걸기</a>
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
    </div>
    <p class="dlg-note">* 공공데이터포털 공개 데이터 기준입니다. 운영 여부·이용 요금은 시설에 직접 확인해 주세요.</p>
  </div>
</dialog>
<script>window.__CARE__ = {cfg};</script>
<script>{CARE_JS}</script>
"""
            + base.footer_html(today, active="care")
        )
        ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "체육·돌봄", "item": f"{SITE}/care-sports/"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE}/care-sports/{slug}.html"}]}
        (CARE_DIR / f"{slug}.html").write_text(base.page_shell(title, desc, f"{SITE}/care-sports/{slug}.html", body, json_ld=ld), encoding="utf-8")

    reg_rows = []
    for slug in ordered_slugs:
        st = stats[slug]
        c = coords[slug]
        sido, sigungu = slug.split("-", 1)
        reg_rows.append({"slug": slug, "sido": sido, "sigungu": sigungu, "n": st["count"], "s": st["s"], "c": st["c"], "t": st["t"],
                         "lat": c["lat"], "lng": c["lng"]})
    (DATA / "care_index.json").write_text(json.dumps({"v": 1, "generated": today, "total": sum(r["n"] for r in reg_rows), "regions": reg_rows},
                                                     ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    counts = {r["slug"]: r["n"] for r in reg_rows}
    ft_all = Counter(r["ftype"] for r in sports)
    hero = (f'<p class="eyebrow">전국 체육시설·지역아동센터·청소년수련시설 아카이브 · 공공데이터포털</p>'
            f'<h1>우리 동네 체육·돌봄,<br>태권도·수영·방과후 한눈에</h1>'
            f'<p class="lead">전국 정상운영 체육시설 <b class="num">{len(sports):,}곳</b>(태권도·수영·당구장·헬스·골프 등), 지역아동센터 <b class="num">{len(child):,}곳</b>, 청소년수련시설 <b class="num">{len(teen):,}곳</b>을 시·군·구별로 찾아보세요. 내 위치 기준 가까운 순 정렬을 지원합니다.</p>'
            f'<div class="quick-stats num"><span>체육시설 <b>{len(sports):,}</b>곳</span><span>지역아동센터 <b>{len(child):,}</b>곳</span><span>청소년수련시설 <b>{len(teen):,}</b>곳</span>'
            f'<span>태권도 <b>{ft_all.get("태권도", 0):,}</b> · 당구장 <b>{ft_all.get("당구장", 0):,}</b> · 체력단련장 <b>{ft_all.get("체력단련장", 0):,}</b></span></div>'
            f'<div class="tab-cta"><a href="/care-sports/{base.region_slug("전라남도", "목포시")}.html">📍 목포시 체육·돌봄 보기</a></div>')
    faq = [
        ("체육시설에는 어떤 곳이 있나요?", f"<p>태권도·합기도·권투 같은 체육도장, 수영·헬스(체력단련장)·당구장·골프연습장·스크린골프·축구장·간이운동장 등이 포함됩니다. 폐업 시설은 빼고 <b>정상운영</b> 시설만 담았습니다.</p>"),
        ("내 위치에서 가까운 순으로 보려면?", "<p>페이지의 정렬을 <b>📍 내 위치 가까운 순</b>으로 바꾸면 됩니다. 브라우저 위치 권한을 허용했다면 현재 좌표 기준 거리, 허용하지 않았다면 시·군·구 중심 좌표 기준으로 정렬합니다.</p>"),
        ("지역아동센터·청소년수련시설은 무엇인가요?", "<p><b>지역아동센터</b>는 초등학생 방과후 돌봄 시설, <b>청소년수련시설</b>은 청소년 수련관·문화의집·수련원 등 청소년 활동 시설입니다. 정원·운영단체·주요시설을 확인할 수 있습니다.</p>"),
    ]
    sources = [
        "<strong>체육시설:</strong> 서울올림픽기념국민체육진흥공단_전국체육시설 정보 (공공데이터포털) — 정상운영 시설 " + f"{len(sports):,}" + "곳",
        "<strong>지역아동센터:</strong> 전국지역아동센터표준데이터 (공공데이터포털) — " + f"{len(child):,}" + "곳",
        "<strong>청소년수련시설:</strong> 전국청소년수련시설표준데이터 (공공데이터포털) — " + f"{len(teen):,}" + "곳",
        "데이터 기준일: " + E(today) + " · 문의: " + E(base.CONTACT_EMAIL),
    ]
    html_text = _index_page(
        tab_key="care", tab_name="체육·돌봄", basepath="/care-sports/", label="체육·돌봄",
        hero_html=hero, body_extra=base.ad_slot("Google AdSense 광고 영역 (체육·돌봄 메인)"), counts=counts, ordered_slugs=ordered_slugs, coords=coords,
        fn_count=lambda s: f'{counts.get(s, 0):,}곳', today=today, faq=faq, sources=sources,
        index_path="/data/care_index.json",
        title=f"체육·돌봄 | {BRAND}",
        desc=f"전국 체육시설 {len(sports):,}곳·지역아동센터 {len(child):,}곳·청소년수련시설 {len(teen):,}곳을 시·군·구별로 찾아보세요. 내 위치 가까운 순.",
    )
    (CARE_DIR / "index.html").write_text(html_text, encoding="utf-8")
    return {"stats": stats, "reg_rows": reg_rows}


# ---------------------------------------------------------------------------
# /care/ — 🧸 돌봄·아동센터 (지역아동센터 · 초등돌봄교실 · 공동육아나눔터 · 아이돌봄서비스 · 틈새돌봄 · 청소년수련시설)
# ---------------------------------------------------------------------------
DOLBOM_KINDS = [
    ("c", "지역아동센터"),
    ("e", "초등돌봄교실"),
    ("g", "공동육아나눔터"),
    ("p", "아이돌봄서비스"),
    ("h", "틈새돌봄"),
    ("t", "청소년수련시설"),
]
DOLBOM_KIND_NM = dict(DOLBOM_KINDS)
DOLBOM_KIND_ORDER = {k: i for i, (k, _n) in enumerate(DOLBOM_KINDS)}

DOLBOM_JS = COMMON_JS + r"""
(function(){
  var CFG = window.__DOLBOM__ || {};
  var ITEMS=[], VIEW=[], shown=0, PAGE=30, cur=null;
  var state={ q:"", kind:"ALL", sort:"name" };
  var $ = function(s){ return document.querySelector(s); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["dolbom"] || "";
  var KIND_CLS={ c:"k-dol-c", e:"k-dol-e", g:"k-dol-g", p:"k-dol-p", h:"k-dol-h", t:"k-dol-t" };
  var KIND_NM={ c:"지역아동센터", e:"초등돌봄교실", g:"공동육아나눔터", p:"아이돌봄서비스", h:"틈새돌봄", t:"청소년수련시설" };
  var FAV_TYPE = "dolbom";
  function num(v){ return Number(v||0); }
  function subName(it){
    if(it.k==="c") return (it.op||'지역아동센터')+' 운영';
    if(it.k==="e") return '초등돌봄교실 · '+(it.op?it.op+' ':'')+'오후 '+num(it.ec&&it.ec[0])+'실';
    if(it.k==="g") return '공동육아나눔터 · 운영 '+(it.op||'-');
    if(it.k==="p") return '아이돌봄서비스 제공기관';
    if(it.k==="h") return '틈새돌봄 · '+(it.dt||'')+(it.ft?(' · '+it.ft):'');
    return (it.og?it.og+' 운영':'청소년수련시설');
  }
  function line(it){
    if(it.k==="c") return '정원 '+num(it.ca)+'명 · 현원 '+num(it.nw)+'명 · 종사자 '+num(it.st)+'명';
    if(it.k==="e") return '오후돌봄 '+num(it.ec&&it.ec[0])+'실/'+num(it.ec&&it.ec[1])+'명'+(it.ec&&it.ec[2]?(' · 저녁 '+num(it.ec[2])+'실/'+num(it.ec[3])+'명'):' · 저녁돌봄 없음');
    if(it.k==="g") return '공동육아나눔터'+(it.op?(' · 운영 '+it.op):'');
    if(it.k==="p") return '대표번호 '+(it.t||'미등록')+(it.fx?(' · 팩스 '+it.fx):'');
    if(it.k==="h") return '틈새돌봄'+(it.dt?(' · '+it.dt):'')+(it.ft?(' · '+it.ft):'')+(it.fd?(' · '+it.fd):'');
    return (it.mf?it.mf.slice(0,60):'청소년 수련·문화 시설');
  }
  function hay(it){ return (it.n+" "+(it.a||"")+" "+(KIND_NM[it.k]||"")+" "+(it.op||"")+" "+(it.og||"")+" "+(it.dt||"")+" "+(it.ft||"")+" "+(it.fd||"")+" "+(it.t||"")).toLowerCase(); }
  function favSnap(it){
    var cat=KIND_NM[it.k]||"돌봄";
    var typ=(it.k==="h"?(it.dt||"틈새돌봄"):(it.k==="g"?"공동육아나눔터":(it.k==="t"?(it.og||"청소년수련시설"):(it.op||KIND_NM[it.k]||""))));
    return { k:FAV_TYPE, id:it.i, name:it.n, cat:cat, type:typ, meta:line(it), addr:it.a||"", phone:it.t||"", href:location.pathname+"#"+encodeURIComponent(it.i), label:(CFG.sido||"")+" "+(CFG.sigungu||"") };
  }
  function toggleFav(it){ if(window.AStore) AStore.toggleFav(favSnap(it)); }
  var listEl=$("#list"), moreEl=$("#more"), emptyEl=$("#empty"), skelEl=$("#skeleton"), countEl=$("#resultCount"), qEl=$("#q"), sortEl=$("#sort"), resetEl=$("#resetBtn");
  function coords(){var G=window.AGeo; if(G){ var c=G.coords(); if(c) return {lat:c.lat, lng:c.lng}; } if(CFG.lat&&CFG.lng) return {lat:CFG.lat, lng:CFG.lng}; return null; }
  function dist(it, c){ if(!c||!it.lat||!it.lng) return 1e9; var R=6371, r=Math.PI/180, dp=(it.lat-c.lat)*r, dl=(it.lng-c.lng)*r, a=Math.sin(dp/2)*Math.sin(dp/2)+Math.cos(c.lat*r)*Math.cos(it.lat*r)*Math.sin(dl/2)*Math.sin(dl/2); return 2*R*Math.asin(Math.sqrt(a)); }
  function match(it){
    if(state.kind!=="ALL" && it.k!==state.kind) return false;
    if(state.q){ var ks=state.q.toLowerCase().split(/\s+/).filter(Boolean); for(var i=0;i<ks.length;i++) if(it._hay.indexOf(ks[i])<0) return false; }
    return true;
  }
  function sortList(arr){ var s=state.sort, c=coords(); return arr.sort(function(x,y){
    if(s==="dist"){ var d=dist(x,c)-dist(y,c); if(Math.abs(d)>1) return d; }
    return x.n.localeCompare(y.n,'ko'); }); }
  function card(it){
    var art=el('article','ac-card'); art.setAttribute('data-id', it.i);
    var main=el('button','ac-main'); main.type='button'; main.setAttribute('aria-label', it.n+' 상세 보기');
    var top=el('div','ac-top'), bd=el('div','ac-badges');
    bd.appendChild(el('span','badge '+(KIND_CLS[it.k]||'k-etc'), KIND_NM[it.k]||'돌봄'));
    top.appendChild(bd);
    var c=coords(); if(c&&it.lat&&it.lng){ var dd=dist(it,c); if(dd<1e8) top.appendChild(el('span','ac-price dist', dd<1? (Math.round(dd*1000)+'m') : (dd.toFixed(1)+'km'))); }
    main.appendChild(top);
    main.appendChild(el('div','ac-name', it.n));
    main.appendChild(el('div','ac-meta', subName(it)));
    main.appendChild(el('div','ic-line', line(it)));
    main.appendChild(el('div','ac-addr', it.a||''));
    main.addEventListener('click', function(){ openDetail(it); });
    art.appendChild(main);
    var acts=el('div','ac-acts');
    var favB=el('button','act-btn fav'); favB.type='button'; favB.setAttribute('data-fav-toggle', it.i); favB.setAttribute('data-fav-type', FAV_TYPE); favB.setAttribute('aria-pressed','false'); favB.textContent='☆ 찜';
    favB.addEventListener('click', function(e){ e.stopPropagation(); toggleFav(it); });
    acts.appendChild(favB);
    if(it.t){ var tel=el('a','act-btn','📞 '+it.t); tel.href='tel:'+it.t.replace(/[^\d+]/g,''); acts.appendChild(tel); }
    var go=el('button','act-btn go','상세 →'); go.type='button'; go.addEventListener('click', function(){ openDetail(it); }); acts.appendChild(go);
    art.appendChild(acts);
    return art;
  }
  function render(reset){ if(reset){ listEl.textContent=''; shown=0; }
    var frag=document.createDocumentFragment(), end=Math.min(shown+PAGE, VIEW.length);
    for(var i=shown;i<end;i++) frag.appendChild(card(VIEW[i]));
    listEl.appendChild(frag); shown=end;
    if(window.AStore) AStore.syncFavButtons(listEl);
    if(shown<VIEW.length){ moreEl.style.display='block'; moreEl.textContent='더 보기 ('+(VIEW.length-shown).toLocaleString('ko-KR')+'곳 남음)'; } else moreEl.style.display='none';
    if(!VIEW.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display=VIEW.length?'none':'flex'; }
  function chipStates(){ document.querySelectorAll('.fbtn').forEach(function(b){ var on=b.getAttribute('data-kind')===state.kind; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on?'true':'false'); });
    if(sortEl.value!==state.sort) sortEl.value=state.sort; resetEl.hidden=!(state.q||state.kind!=='ALL'); }
  function syncUrl(){ var p=new URLSearchParams(); if(state.q)p.set('q',state.q); if(state.kind!=='ALL')p.set('kind',state.kind); if(state.sort!=='name')p.set('sort',state.sort);
    var qs=p.toString(); try{ history.replaceState(null,'', location.pathname+(qs?'?'+qs:'')+(location.hash||'')); }catch(e){} }
  function apply(reset){ VIEW=sortList(ITEMS.filter(match)); if(reset!==false) render(true); countEl.textContent=VIEW.length.toLocaleString('ko-KR'); chipStates(); syncUrl(); }
  function loadFromUrl(){ var p=new URLSearchParams(location.search); if(p.get('q')){ state.q=p.get('q'); qEl.value=state.q; } if(p.get('kind')) state.kind=p.get('kind'); if(p.get('sort')) state.sort=p.get('sort'); }
  function openDetail(it){
    cur=it; var dlg=$('#detail'); $('#dName').textContent=it.n;
    var b=$('#dBadges'); b.textContent=''; b.appendChild(el('span','badge '+(KIND_CLS[it.k]||'k-etc'), KIND_NM[it.k]||'돌봄'));
    if(it.k==="h"&&it.dt) b.appendChild(el('span','badge ghost', it.dt));
    if(it.k==="e"&&it.op) b.appendChild(el('span','badge ghost', it.op));
    var km=function(v){ return v?(Number(v).toLocaleString('ko-KR')+'㎡'):'-'; };
    var rows=[];
    if(it.k==="c"){ rows=[['운영형태', it.op||'-'],['주소', it.a||'-'],['전화', it.t||'미등록'],['운영시간','시설에 직접 확인'],['정원', num(it.ca)+'명'],['현원', num(it.nw)+'명'],['종사자', num(it.st)+'명'],['면적', km(it.ar)],['대표자', it.rp||'-'],['기준일', it.rf||'-']]; }
    else if(it.k==="e"){ var ec=it.ec||[]; rows=[['시설유형','초등돌봄교실 (초등학교 방과후 돌봄)'],['주소', it.a||'-'],['전화', it.t||'미등록'],['운영시간','학교에 직접 확인'],['오후돌봄', num(ec[0])+'실 / '+num(ec[1]).toLocaleString('ko-KR')+'명'],['저녁돌봄', ec[2]?(num(ec[2])+'실 / '+num(ec[3]).toLocaleString('ko-KR')+'명'):'미운영'],['방과후 프로그램', it.pg?num(it.pg)+'개 (수강 '+num(it.pe).toLocaleString('ko-KR')+'명)':'-'],['정원(참여인원 기준)','오후 '+num(ec[1]).toLocaleString('ko-KR')+'명'+(ec[2]?(' · 저녁 '+num(ec[3]).toLocaleString('ko-KR')+'명'):'')],['기준연도', it.rf||'-']]; }
    else if(it.k==="g"){ rows=[['시설유형','공동육아나눔터 (부모·조부모 함께 육아)'],['운영기관', it.op||'-'],['주소', it.a||'-'],['전화', it.t||'미등록'],['운영시간','시설에 직접 확인'],['기준일', it.rf||'-']]; }
    else if(it.k==="p"){ rows=[['시설유형','아이돌봄서비스 제공기관'],['주소', (it.a||'-')+' (시·군·구까지만 공개)'],['대표번호', it.t||'미등록'],['팩스', it.fx||'-'],['운영시간','기관에 직접 확인'],['기준일', it.rf||'-']]; }
    else if(it.k==="h"){ rows=[['시설유형','거점형 틈새돌봄 ('+(it.dt||'유형 확인')+')'],['돌봄 유형', it.dt||'-'],['기관 유형', it.ft||'-'],['설립 유형', it.fd||'-'],['주소', it.a||'-'],['전화', it.t||'미등록'],['운영시간','돌봄 유형에 따라 상이 — 전화 확인'],['기준일', it.rf||'-']]; }
    else { rows=[['주소', it.a||'-'],['전화', it.t||'미등록'],['운영단체', it.og||'-'],['운영단체 전화', it.ot||'-'],['주요시설', it.mf||'-'],['부지면적', km(it.pl)],['연면적', km(it.gf)],['직원 수', it.st?num(it.st)+'명':'-'],['대표자', it.rp||'-'],['기준일', it.rf||'-']]; }
    var info=$('#dInfo'); info.textContent=''; rows.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',String(r[1]))); info.appendChild(tr); });
    var tel=$('#dTel'); if(it.t){ tel.style.display='inline-flex'; tel.href='tel:'+it.t.replace(/[^\d+]/g,''); tel.textContent='📞 '+it.t; } else tel.style.display='none';
    var qq=encodeURIComponent((it.n+' '+(it.a||'')).trim()); $('#dMapN').href='https://map.naver.com/p/search/'+qq; $('#dMapK').href='https://map.kakao.com/link/search/'+qq;
    var dfav=$('#dFav'); if(dfav){ dfav.setAttribute('data-fav-toggle', it.i); dfav.setAttribute('data-fav-type', FAV_TYPE); dfav.setAttribute('data-fav-off','☆ 찜하기'); if(window.AStore) AStore.syncFavButtons(dlg); }
    if(dlg.showModal){ if(!dlg.open) dlg.showModal(); } else dlg.setAttribute('open','');
    try{ history.replaceState(null,'', location.pathname+location.search+'#'+encodeURIComponent(it.i)); }catch(e){}
  }
  function closeDetail(){ var dlg=$('#detail'); if(dlg.open) dlg.close(); try{ history.replaceState(null,'', location.pathname+location.search); }catch(e){} }
  function openByHash(){ var h=decodeURIComponent((location.hash||'').slice(1)); if(!h) return false; for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===h){ openDetail(ITEMS[i]); return true; } return false; }
  window.AOpenDetailById=function(id){ for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===String(id)){ openDetail(ITEMS[i]); return true; } return false; };
  function wire(){
    qEl.addEventListener('input', function(){ state.q=qEl.value.trim(); apply(); });
    sortEl.addEventListener('change', function(){ state.sort=sortEl.value; apply(); });
    document.querySelectorAll('.fbtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.kind=btn.getAttribute('data-kind'); apply(); }); });
    resetEl.addEventListener('click', function(){ state.q=''; state.kind='ALL'; state.sort='name'; qEl.value=''; apply(); });
    moreEl.addEventListener('click', function(){ render(false); });
    $('#dClose').addEventListener('click', closeDetail);
    $('#dFav').addEventListener('click', function(){ if(cur) toggleFav(cur); });
    var dlg=$('#detail'); dlg.addEventListener('click', function(e){ if(e.target===dlg) closeDetail(); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&dlg.open) closeDetail(); });
    window.addEventListener('hashchange', openByHash);
    window.addEventListener('ageo', function(){ if(state.sort==='dist') apply(); });
    bindClear();
  }
  function init(){ wire(); fetch('/data/dolbom/'+encodeURIComponent(CFG.slug)+'.json').then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(d){ ITEMS=d.items||[]; ITEMS.forEach(function(it){ it._hay=hay(it); }); if(skelEl) skelEl.style.display='none'; loadFromUrl(); apply(); openByHash(); }).catch(function(err){ if(skelEl) skelEl.style.display='none'; var le=$('#loading'); if(le){ le.style.display='block'; le.textContent='돌봄·아동센터 목록을 불러오지 못했습니다. ('+err.message+')'; } }); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def _dedupe_rich(rows, keyfn, scorefn):
    """같은 이름·주소의 중복 레코드는 정보가 더 채워진 쪽(점수 높은 쪽)만 남긴다."""
    best = {}
    for r in rows:
        key = keyfn(r)
        if key not in best or scorefn(r) > scorefn(best[key]):
            best[key] = r
    return list(best.values())


def build_dolbom(coords, ordered_slugs, today) -> dict:
    child = _load(ROOT / "data" / "child_centers.json", []) or []
    teen = _load(ROOT / "data" / "teen_facilities.json", []) or []
    extra = (_load(ROOT / "data" / "dolbom_extra.json", {}) or {}).get("items", []) or []
    schools = _load(ROOT / "data" / "neis_schools.json", []) or []
    si_doc = _load(ROOT / "data" / "schoolinfo.json", {}) or {}
    si_all = si_doc.get("schools", {}) or {}
    si_year = si_doc.get("year", "")
    extra_meta = _load(ROOT / "data" / "dolbom_meta.json", {}) or {}
    for d in (DOLBOM_DIR, D_DOLBOM):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    by_slug = defaultdict(list)

    # 1) 지역아동센터 — 표준데이터에 같은 시설이 기준일만 다른 중복 80건 → 정보가 채워진 레코드만
    child_u = _dedupe_rich(child, lambda r: (r.get("name"), r.get("addr")),
                           lambda r: sum(1 for k in ("cap", "now", "staff", "area", "rep") if r.get(k)))
    for i, r in enumerate(child_u):
        if r.get("slug") in coords:
            by_slug[r["slug"]].append({"k": "c", "i": f"c{i}", "n": r["name"], "a": r.get("addr", ""), "t": r.get("tel", ""),
                                       "lat": r.get("lat"), "lng": r.get("lng"), "ca": r.get("cap"), "nw": r.get("now"),
                                       "st": r.get("staff"), "op": r.get("oper", ""), "rp": r.get("rep", ""),
                                       "ar": r.get("area"), "rf": r.get("ref", "")})

    # 2) 초등돌봄교실 — 학교알리미 공시(59 방과후학교)에서 오후·저녁 돌봄교실을 운영하는 초등학교
    by_id = {s.get("id"): s for s in schools}
    ne = 0
    for sid, v in si_all.items():
        s = by_id.get(sid)
        if not s or s.get("kind") != "초등학교":
            continue
        af = list(v.get("af") or []) + [0] * 11
        pm_r, pm_k, dn_r, dn_k = af[7], af[8], af[9], af[10]
        if not (pm_r or dn_r):
            continue
        slug = base.region_slug(s.get("sido", ""), s.get("sigungu", ""))
        if slug not in coords:
            continue
        c = coords[slug]
        ne += 1
        by_slug[slug].append({"k": "e", "i": f"e{ne}", "n": s.get("name", ""), "a": s.get("addr", ""), "t": s.get("tel", ""),
                              "lat": v.get("la") or c["lat"], "lng": v.get("lo") or c["lng"], "op": s.get("fond", ""),
                              "ec": [pm_r, pm_k, dn_r, dn_k], "pg": af[0], "pe": af[1], "rf": si_year})

    # 3) 공동육아나눔터(g) · 아이돌봄서비스 제공기관(p) · 틈새돌봄(h) — 전국 통합 파일데이터(좌표는 시·군·구 중심)
    for i, r in enumerate(extra):
        slug = r.get("slug")
        if slug not in coords:
            continue
        c = coords[slug]
        it = {"k": r["k"], "i": f"{r['k']}{i}", "n": r.get("n", ""), "a": r.get("a", ""), "t": r.get("t", ""),
              "lat": c["lat"], "lng": c["lng"], "rf": r.get("rf", "")}
        for key in ("op", "fx", "dt", "ft", "fd"):
            if r.get(key):
                it[key] = r[key]
        by_slug[slug].append(it)

    # 4) 청소년수련시설 — 표준데이터 중복 1건 정리
    teen_u = _dedupe_rich(teen, lambda r: (r.get("name"), r.get("addr")),
                          lambda r: sum(1 for k in ("plot", "gfa", "staff", "rep", "main") if r.get(k)))
    for i, r in enumerate(teen_u):
        if r.get("slug") in coords:
            by_slug[r["slug"]].append({"k": "t", "i": f"t{i}", "n": r["name"], "a": r.get("addr", ""), "t": r.get("tel", ""),
                                       "lat": r.get("lat"), "lng": r.get("lng"), "og": r.get("org", ""), "ot": r.get("orgTel", ""),
                                       "mf": r.get("main", ""), "rp": r.get("rep", ""), "pl": r.get("plot"), "gf": r.get("gfa"),
                                       "st": r.get("staff"), "rf": r.get("ref", "")})

    stats = {}
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        cc = Counter(x["k"] for x in arr)
        st = {"slug": slug, "count": len(arr)}
        for k, _n in DOLBOM_KINDS:
            st[k] = cc.get(k, 0)
        stats[slug] = st

    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        st = stats[slug]
        sido, sigungu = slug.split("-", 1)
        arr_sorted = sorted(arr, key=lambda x: (DOLBOM_KIND_ORDER.get(x["k"], 9), x["n"]))
        payload = {"slug": slug, "sido": sido, "sigungu": sigungu, "count": len(arr),
                   **{k: st[k] for k, _n in DOLBOM_KINDS},
                   "lat": coords[slug]["lat"], "lng": coords[slug]["lng"], "updated": today, "items": arr_sorted}
        (D_DOLBOM / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # 2026-12-31 SEO — 정적 시설 이름 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
        ssr_rows = [(x["n"], x["i"], " · ".join(v for v in [DOLBOM_KIND_NM.get(x["k"], "돌봄"), x.get("a") or ""] if v)) for x in arr_sorted]
        ssr_block, empty_html = base.ssr_region_block("care", slug, sigungu, "돌봄·아동센터", ssr_rows,
                                                      "조건에 맞는 돌봄·아동센터가 없습니다.", "검색어나 유형 필터를 바꿔 보세요.")

        kind_btns = [f'<button type="button" class="fbtn active" data-kind="ALL" aria-pressed="true">전체 <small>{len(arr):,}</small></button>']
        for k, nm in DOLBOM_KINDS:
            if st[k]:
                kind_btns.append(f'<button type="button" class="fbtn" data-kind="{k}" aria-pressed="false">{E(nm)} <small>{st[k]:,}</small></button>')
        kpis = f'<div class="kpi"><div class="num">{len(arr):,}</div><div class="lbl">돌봄·아동센터 전체</div></div>'
        kpis += "".join(f'<div class="kpi"><div class="num">{st[k]:,}</div><div class="lbl">{E(nm)}</div></div>' for k, nm in DOLBOM_KINDS if st[k])
        related = _regions_related(slug, sido, ordered_slugs, stats, "/care/", lambda d: f'{d["count"]:,}곳', coords)
        h1 = f"{sigungu} 돌봄·아동센터"
        _D_SHORT = {"c": "지역아동센터", "e": "초등돌봄", "g": "공동육아", "p": "아이돌봄", "h": "틈새돌봄", "t": "청소년"}
        _D_LONG = {"c": "지역아동센터", "e": "초등돌봄교실 운영교", "g": "공동육아나눔터", "p": "아이돌봄서비스 제공기관", "h": "틈새돌봄", "t": "청소년수련시설"}
        nz = [(k, nm) for k, nm in DOLBOM_KINDS if st[k]]
        z0 = [_D_LONG[k] for k, _nm in DOLBOM_KINDS if not st[k]]
        h1sub = " · ".join(f"{_D_SHORT[k]} {st[k]:,}" for k, _ in nz) or "0곳"
        if arr:
            summary = (f"{E(sido)} {E(sigungu)}에는 " + ", ".join(f"{_D_LONG[k]} {st[k]:,}곳" for k, _ in nz) + "이 있습니다. "
                       "학부모가 방과후·아침·저녁·휴일 돌봄 기관을 유형별로 한 화면에서 찾아볼 수 있습니다."
                       + (f" <span class=\"note\">({"·".join(z0)}은 원본 공공데이터에 이 지역이 등재되지 않아 0곳으로 표시됩니다.)</span>" if z0 else ""))
        else:
            summary = f"{E(sido)} {E(sigungu)}에는 등록된 돌봄·아동센터가 없습니다."
        title = f"{h1} (돌봄·아동센터 {len(arr):,}곳) | {BRAND}"
        desc = (f"{sido} {sigungu} 지역아동센터 {st['c']:,}곳·초등돌봄교실 {st['e']:,}곳·공동육아나눔터 {st['g']:,}곳·아이돌봄서비스 {st['p']:,}곳·"
                f"틈새돌봄 {st['h']:,}곳·청소년수련시설 {st['t']:,}곳. 유형 필터와 내 위치 기준 가까운 순 정렬.")
        cfg = json.dumps({"slug": slug, "sido": sido, "sigungu": sigungu, "lat": coords[slug]["lat"], "lng": coords[slug]["lng"]}, ensure_ascii=False)
        crumbs = [("홈", "/"), ("돌봄·아동센터", "/care/"), (sigungu, "")]
        body = (
            base.top_html(crumbs, active="dolbom", tab="dolbom", loc_region=slug, today=today, loc_base="/care/", loc_text="돌봄·아동센터 보기")
            + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">{h1sub}</span></h1>
  <p class="summary">{summary}</p>
</header>
<div class="kpis">
  {kpis}
</div>
<section class="controls card" aria-label="돌봄·아동센터 검색과 필터">
  <div class="csearch"><span class="bs-ic">{base.SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="시설명·유형·동네 검색 (예: 지역아동센터, 초등돌봄, 공동육아)" autocomplete="off" aria-label="돌봄 시설명·유형 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <select id="sort" aria-label="정렬"><option value="name">이름순</option><option value="dist">📍 내 위치 가까운 순</option></select>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="돌봄 유형 필터"><span class="chip-l">유형</span>
    {"".join(kind_btns)}
  </div>
</section>
<div class="result-bar"><span>돌봄·아동센터 <strong id="resultCount">{len(arr):,}</strong>곳</span><span class="note" id="activeFilters">지역아동센터·초등돌봄교실(학교알리미)·공동육아나눔터·아이돌봄서비스·틈새돌봄·청소년수련시설 공공데이터 기준</span></div>
<div class="loading" id="loading" style="display:none"></div>
{ssr_block}
<div class="list" id="skeleton" aria-hidden="true">{base.skeleton_cards(6)}</div>
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
<section class="card" aria-label="돌봄·아동센터 안내">
  <h2 style="margin-top:0">돌봄·아동센터 데이터 읽는 법</h2>
  <details class="guide"><summary>유형별 돌봄 기관 안내 <span>펼쳐 보기</span></summary>
    <ul>
      <li><b>지역아동센터</b>는 초등학생 방과후 돌봄을 제공하는 지역사회 시설입니다. 정원·현원·종사자 수를 확인할 수 있습니다(같은 시설 중복 공시는 최신 정보로 정리).</li>
      <li><b>초등돌봄교실</b>은 학교알리미 공시(방과후학교)에 오후·저녁 돌봄교실을 운영한다고 공시한 초등학교입니다. 교실 수와 참여 학생 수는 공시 기준입니다.</li>
      <li><b>공동육아나눔터</b>는 부모·조부모가 함께 아이를 돌보는 가족센터 운영 공간, <b>아이돌봄서비스 제공기관</b>은 아이돌보미 파견 서비스를 신청하는 기관입니다.</li>
      <li><b>틈새돌봄(거점형)</b>은 토요·휴일·저녁·아침·방학에 운영하는 유치원·어린이집 거점 돌봄 기관입니다. 돌봄 유형은 기관별로 다릅니다.</li>
      <li><b>청소년수련시설</b>은 청소년 수련관·문화의집·수련원 등 청소년 활동·방과후 프로그램을 운영하는 시설입니다.</li>
      <li><b>📍 내 위치 가까운 순</b> 정렬은 브라우저 위치(허용한 경우) 또는 시·군·구 중심 좌표를 기준으로 계산합니다. 좌표가 없는 파일데이터는 시·군·구 중심 좌표를 씁니다.</li>
    </ul>
  </details>
  <div class="tab-cta"><a href="/care-sports/{slug}.html">⚽ {E(sigungu)} 체육시설 보기</a></div>
</section>
{related}
<p class="note" style="margin-top:22px;">* 전국지역아동센터표준데이터·전국청소년수련시설표준데이터·학교알리미 공시·한국건강가정진흥원 전국 공동육아나눔터 기관현황·아이돌봄서비스제공기관·교육부 시도별 거점형 돌봄 기관 현황(틈새돌봄)(공공데이터포털) 기준입니다. 운영·모집 여부는 시설에 직접 확인해 주세요.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-tools"><button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button></div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn teal" id="dTel" href="#">📞 전화 걸기</a>
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
    </div>
    <p class="dlg-note">* 공공데이터포털 공개 데이터 기준입니다. 운영 시간·모집 여부는 시설에 직접 확인해 주세요.</p>
  </div>
</dialog>
<script>window.__DOLBOM__ = {cfg};</script>
<script>{DOLBOM_JS}</script>
"""
            + base.footer_html(today, active="dolbom")
        )
        ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "돌봄·아동센터", "item": f"{SITE}/care/"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE}/care/{slug}.html"}]}
        (DOLBOM_DIR / f"{slug}.html").write_text(base.page_shell(title, desc, f"{SITE}/care/{slug}.html", body, json_ld=ld), encoding="utf-8")

    reg_rows = []
    for slug in ordered_slugs:
        st = stats[slug]
        c = coords[slug]
        sido, sigungu = slug.split("-", 1)
        row = {"slug": slug, "sido": sido, "sigungu": sigungu, "n": st["count"], "lat": c["lat"], "lng": c["lng"]}
        for k, _n in DOLBOM_KINDS:
            row[k] = st[k]
        reg_rows.append(row)
    totals = {k: sum(r[k] for r in reg_rows) for k, _n in DOLBOM_KINDS}
    grand = sum(r["n"] for r in reg_rows)
    (DATA / "dolbom_index.json").write_text(json.dumps({"v": 1, "generated": today, "total": grand, "counts": totals, "regions": reg_rows},
                                                       ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    counts = {r["slug"]: r["n"] for r in reg_rows}
    hero = (f'<p class="eyebrow">전국 돌봄·아동센터 아카이브 · 공공데이터포털 · 학교알리미</p>'
            f'<h1>우리 동네 돌봄·아동센터,<br>지역아동센터·초등돌봄·공동육아 한눈에</h1>'
            f'<p class="lead">전국 <b class="num">{grand:,}곳</b>의 돌봄 기관을 한 탭에서 유형별로 찾아보세요. '
            f'지역아동센터 <b class="num">{totals["c"]:,}곳</b>, 초등돌봄교실 운영교 <b class="num">{totals["e"]:,}곳</b>, '
            f'공동육아나눔터 <b class="num">{totals["g"]:,}곳</b>, 아이돌봄서비스 제공기관 <b class="num">{totals["p"]:,}곳</b>, '
            f'틈새돌봄 <b class="num">{totals["h"]:,}곳</b>, 청소년수련시설 <b class="num">{totals["t"]:,}곳</b>입니다. '
            '유형 칩과 내 위치 기준 가까운 순 정렬을 지원합니다.</p>'
            f'<div class="quick-stats num"><span>돌봄·아동센터 전체 <b>{grand:,}</b>곳</span><span>지역아동센터 <b>{totals["c"]:,}</b>곳</span><span>초등돌봄교실 <b>{totals["e"]:,}</b>교</span>'
            f'<span>공동육아나눔터 <b>{totals["g"]:,}</b>곳</span><span>아이돌봄서비스 <b>{totals["p"]:,}</b>곳</span>'
            f'<span>틈새돌봄 <b>{totals["h"]:,}</b>곳</span><span>청소년수련시설 <b>{totals["t"]:,}</b>곳</span></div>'
            f'<div class="tab-cta"><a href="/care/{base.region_slug("전라남도", "목포시")}.html">📍 목포시 돌봄·아동센터 보기</a>'
            f'<a href="/care-sports/">⚽ 체육시설 보기</a></div>')
    faq = [
        ("돌봄·아동센터 탭에는 어떤 기관이 있나요?",
         f"<p><b>지역아동센터</b>({totals['c']:,}곳), <b>초등돌봄교실</b> 운영 초등학교({totals['e']:,}교), <b>공동육아나눔터</b>({totals['g']:,}곳), <b>아이돌봄서비스 제공기관</b>({totals['p']:,}곳), <b>틈새돌봄</b>({totals['h']:,}곳), <b>청소년수련시설</b>({totals['t']:,}곳)을 한 화면에 모았습니다. 위쪽 <b>유형</b> 칩으로 원하는 돌봄만 골라 볼 수 있습니다.</p>"),
        ("우리 아이에게 맞는 돌봄을 어떻게 찾나요?",
         "<p>지역 페이지에서 <b>📍 내 위치 가까운 순</b>으로 정렬하고, <b>초등돌봄교실</b>·<b>틈새돌봄</b>·<b>공동육아나눔터</b> 등 유형 칩을 눌러 좁혀 보세요. 카드를 누르면 정원·운영기관·전화·지도 링크와 운영시간 안내가 열립니다.</p>"),
        ("틈새돌봄은 무엇인가요?",
         "<p><b>틈새돌봄</b>은 평일 아침·저녁, 토요일·일요일·휴일, 방학처럼 돌봄 공백이 생기는 시간에 운영하는 <b>거점형 돌봄 기관</b>(유치원·어린이집)입니다. 기관마다 운영하는 돌봄 유형이 달라 상세 화면의 <b>돌봄 유형</b>을 확인하세요.</p>"),
        ("데이터는 얼마나 최신인가요?",
         f"<p>지역아동센터는 표준데이터 최신 기준일(시설별 기준일 표시), 초등돌봄교실은 학교알리미 {E(si_year)}년 공시, 공동육아나눔터·아이돌봄서비스·틈새돌봄은 공공데이터포털 전국 파일데이터 기준입니다. 모집·운영 여부는 시설에 직접 확인해 주세요.</p>"),
    ]
    sources = [
        "<strong>지역아동센터:</strong> 전국지역아동센터표준데이터 (공공데이터포털) — " + f"{totals['c']:,}곳 (중복 공시 정리)",
        "<strong>초등돌봄교실:</strong> 학교알리미(한국교육학술정보원) OpenAPI 방과후학교(59) 공시 — " + f"{totals['e']:,}교",
        "<strong>공동육아나눔터:</strong> 한국건강가정진흥원_전국 공동육아나눔터 기관현황 (공공데이터포털) — " + f"{totals['g']:,}곳",
        "<strong>아이돌봄서비스 제공기관:</strong> 한국건강가정진흥원_아이돌봄서비스제공기관 (공공데이터포털) — " + f"{totals['p']:,}곳",
        "<strong>틈새돌봄(거점형):</strong> 교육부_시도별 거점형 돌봄 기관 현황_틈새돌봄 (공공데이터포털) — " + f"{totals['h']:,}곳",
        "<strong>청소년수련시설:</strong> 전국청소년수련시설표준데이터 (공공데이터포털) — " + f"{totals['t']:,}곳",
        "데이터 기준일: " + E(today) + " · 문의: " + E(base.CONTACT_EMAIL),
    ]
    html_text = _index_page(
        tab_key="dolbom", tab_name="돌봄·아동센터", basepath="/care/", label="돌봄·아동센터",
        hero_html=hero, body_extra=base.ad_slot("Google AdSense 광고 영역 (돌봄·아동센터 메인)"), counts=counts, ordered_slugs=ordered_slugs, coords=coords,
        fn_count=lambda s: f'{counts.get(s, 0):,}곳', today=today, faq=faq, sources=sources,
        index_path="/data/dolbom_index.json",
        title=f"돌봄·아동센터 | {BRAND}",
        desc=f"전국 돌봄·아동센터 {grand:,}곳 — 지역아동센터·초등돌봄교실·공동육아나눔터·아이돌봄서비스·틈새돌봄·청소년수련시설을 시·군·구별로. 유형 필터·내 위치 가까운 순.",
    )
    (DOLBOM_DIR / "index.html").write_text(html_text, encoding="utf-8")
    return {"stats": stats, "reg_rows": reg_rows, "totals": totals}


# ---------------------------------------------------------------------------
# 🚸 /safety/ — 안전·놀이터 (어린이보호구역·스쿨존·CCTV)
# ---------------------------------------------------------------------------
SAFETY_KINDS = [("초등학교", "초등학교"), ("유치원", "유치원"), ("어린이집", "어린이집"),
                ("특수학교", "특수학교"), ("기타", "학원·대안·기타")]
SAFETY_KIND_ORDER = {"초등학교": 0, "유치원": 1, "어린이집": 2, "특수학교": 3, "기타": 4, "놀이시설": 5}
SAFETY_PLAY_NOTE = "어린이놀이시설(놀이터) 정보는 준비 중입니다."


def _safety_kind(kd: str) -> str:
    return kd if kd in ("초등학교", "유치원", "어린이집", "특수학교") else "기타"


SAFETY_JS = COMMON_JS + r"""
(function(){
  var CFG = window.__SAFETY__ || {};
  var ITEMS=[], VIEW=[], shown=0, PAGE=30, cur=null;
  var state={ q:"", kind:"ALL", cctvOnly:false, sort:"name", place:"ALL", oper:"ALL" };
  var TOPP = (CFG && CFG.places) || [];
  var $ = function(s){ return document.querySelector(s); };
  var EMPTY_HTML = (window.AcademyEmptyMsg || {})["safety"] || "";
  var KIND_CLS={ "초등학교":"k-sz-elem", "유치원":"k-sz-kids", "어린이집":"k-sz-day", "특수학교":"k-sz-spec", "기타":"k-sz-etc", "놀이시설":"k-sz-play" };
  var FAV_TYPE = "safety";
  function num(v){ return Number(v||0); }
  function kindKey(it){ if(it.k==="p") return "놀이시설"; var kd=it.kd||"기타"; return (kd==="초등학교"||kd==="유치원"||kd==="어린이집"||kd==="특수학교")?kd:"기타"; }
  function kindNm(it){ return it.k==="p" ? "놀이시설" : (it.kd||"기타"); }
  function cctvTxt(it){ if(it.k==="p") return ""; if(it.cy==="Y") return it.cn ? ("📹 CCTV "+num(it.cn)+"대") : "📹 CCTV 설치"; return "📹 CCTV 없음"; }
  function cctvLine(it){ if(it.k==="p") return "어린이놀이시설"; if(it.cy==="Y") return "CCTV "+(it.cn?(num(it.cn)+"대 설치"):"설치(대수 미상)"); return "CCTV 미설치"; }
  function line(it){ if(it.k==="p") return [it.ino||"", it.oper||"", it.instl?("설치 "+it.instl):""].filter(Boolean).join(" · "); return [it.pol||"관할경찰서 미등록", it.w?("보호구역 도로폭 "+it.w+"m"):"", cctvLine(it)].filter(Boolean).join(" · "); }
  function hay(it){ return (it.n+" "+(it.a||"")+" "+(it.jb||"")+" "+(it.kd||"")+" "+(it.pol||"")+" "+(it.org||"")+" "+(it.place||"")+" "+(it.oper||"")+" "+(it.ino||"")+" "+(it.rgn||"")).toLowerCase(); }
  function favSnap(it){ return { k:FAV_TYPE, id:it.i, name:it.n, cat:kindNm(it), type:(it.k==="p"?"어린이놀이시설":"어린이보호구역"), meta:line(it), addr:it.a||"", phone:"", href:location.pathname+"#"+encodeURIComponent(it.i), label:(CFG.sido||"")+" "+(CFG.sigungu||"") }; }
  function toggleFav(it){ if(window.AStore) AStore.toggleFav(favSnap(it)); }
  var listEl=$("#list"), moreEl=$("#more"), emptyEl=$("#empty"), skelEl=$("#skeleton"), countEl=$("#resultCount"), qEl=$("#q"), sortEl=$("#sort"), resetEl=$("#resetBtn"), cctvEl=$("#cctvOnly"), afEl=$("#activeFilters");
  function coords(){var G=window.AGeo; if(G){ var c=G.coords(); if(c) return {lat:c.lat, lng:c.lng}; } if(CFG.lat&&CFG.lng) return {lat:CFG.lat, lng:CFG.lng}; return null; }
  function dist(it, c){ if(!c||!it.lat||!it.lng) return 1e9; var R=6371, r=Math.PI/180, dp=(it.lat-c.lat)*r, dl=(it.lng-c.lng)*r, a=Math.sin(dp/2)*Math.sin(dp/2)+Math.cos(c.lat*r)*Math.cos(it.lat*r)*Math.sin(dl/2)*Math.sin(dl/2); return 2*R*Math.asin(Math.sqrt(a)); }
  function placeMatch(it){ if(state.place==="ALL") return true; if(state.place==="__etc") return TOPP.indexOf(it.place||"")<0; return (it.place||"")===state.place; }
  function match(it){
    if(state.kind!=="ALL"){ if(state.kind==="놀이시설"){ if(it.k!=="p") return false; } else if(it.k==="p" || kindKey(it)!==state.kind) return false; }
    if(it.k==="p"){ if(state.kind==="놀이시설"){ if(!placeMatch(it)) return false; if(state.oper!=="ALL" && (it.oper||"")!==state.oper) return false; } }
    else if(state.cctvOnly && !(it.k==="z" && it.cy==="Y")) return false;
    if(state.q){ var ks=state.q.toLowerCase().split(/\s+/).filter(Boolean); for(var i=0;i<ks.length;i++) if(it._hay.indexOf(ks[i])<0) return false; }
    return true;
  }
  function sortList(arr){ var s=state.sort, c=coords(); return arr.sort(function(x,y){
    if(s==="dist"){ var d=dist(x,c)-dist(y,c); if(Math.abs(d)>1) return d; }
    if(s==="cctv"){ var cx=(x.k==="z"&&x.cy==="Y")?(num(x.cn)||1):0, cy=(y.k==="z"&&y.cy==="Y")?(num(y.cn)||1):0; if(cy!==cx) return cy-cx; }
    return x.n.localeCompare(y.n,'ko'); }); }
  function card(it){
    var art=el('article','ac-card'); art.setAttribute('data-id', it.i);
    var main=el('button','ac-main'); main.type='button'; main.setAttribute('aria-label', it.n+' 상세 보기');
    var top=el('div','ac-top'), bd=el('div','ac-badges');
    bd.appendChild(el('span','badge '+(KIND_CLS[kindKey(it)]||'k-sz-etc'), (it.k==="p"?'🧸 ':'🚸 ')+kindNm(it)));
    if(it.k==="z") bd.appendChild(el('span','badge '+(it.cy==="Y"?'sz':'ghost'), cctvTxt(it)));
    if(it.k==="p"){ if(it.ino) bd.appendChild(el('span','badge ghost', it.ino)); if(it.oper && it.oper!=="운영") bd.appendChild(el('span','badge ghost', '⛔ '+it.oper)); }
    top.appendChild(bd);
    var c=coords(); if(c&&it.lat&&it.lng){ var dd=dist(it,c); if(dd<1e8) top.appendChild(el('span','ac-price dist', dd<1? (Math.round(dd*1000)+'m') : (dd.toFixed(1)+'km'))); }
    main.appendChild(top);
    main.appendChild(el('div','ac-name', it.n));
    main.appendChild(el('div','ac-meta', kindNm(it)+(it.k==="p" ? (it.place?(' · '+it.place):'') : (it.pol?(' · '+it.pol):''))));
    main.appendChild(el('div','ic-line', line(it)));
    main.appendChild(el('div','ac-addr', it.a||''));
    main.addEventListener('click', function(){ openDetail(it); });
    art.appendChild(main);
    var acts=el('div','ac-acts');
    var favB=el('button','act-btn fav'); favB.type='button'; favB.setAttribute('data-fav-toggle', it.i); favB.setAttribute('data-fav-type', FAV_TYPE); favB.setAttribute('aria-pressed','false'); favB.textContent='☆ 찜';
    favB.addEventListener('click', function(e){ e.stopPropagation(); toggleFav(it); });
    acts.appendChild(favB);
    var go=el('button','act-btn go','상세 →'); go.type='button'; go.addEventListener('click', function(){ openDetail(it); }); acts.appendChild(go);
    art.appendChild(acts);
    return art;
  }
  function render(reset){ if(reset){ listEl.textContent=''; shown=0; }
    var frag=document.createDocumentFragment(), end=Math.min(shown+PAGE, VIEW.length);
    for(var i=shown;i<end;i++) frag.appendChild(card(VIEW[i]));
    listEl.appendChild(frag); shown=end;
    if(window.AStore) AStore.syncFavButtons(listEl);
    if(shown<VIEW.length){ moreEl.style.display='block'; moreEl.textContent='더 보기 ('+(VIEW.length-shown).toLocaleString('ko-KR')+'곳 남음)'; } else moreEl.style.display='none';
    if(!VIEW.length && emptyEl && !emptyEl.firstChild) emptyEl.innerHTML = EMPTY_HTML;
    emptyEl.style.display=VIEW.length?'none':'flex'; }
  function chipStates(){
    document.querySelectorAll('.fbtn[data-kind]').forEach(function(b){ var on=b.getAttribute('data-kind')===state.kind; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on?'true':'false'); });
    document.querySelectorAll('.pbtn').forEach(function(b){ var on=b.getAttribute('data-place')===state.place; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on?'true':'false'); });
    document.querySelectorAll('.obtn').forEach(function(b){ var on=b.getAttribute('data-oper')===state.oper; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on?'true':'false'); });
    var isPlay=state.kind==='놀이시설';
    var pf=$('#playFilters'), po=$('#playOper'), ct=$('#cctvWrap');
    if(pf) pf.hidden=!isPlay; if(po) po.hidden=!isPlay; if(ct) ct.hidden=isPlay;
    if(cctvEl) cctvEl.checked=state.cctvOnly;
    if(sortEl.value!==state.sort) sortEl.value=state.sort; resetEl.hidden=!(state.q||state.kind!=='ALL'||state.cctvOnly||state.place!=='ALL'||state.oper!=='ALL'); }
  function syncUrl(){ var p=new URLSearchParams(); if(state.q)p.set('q',state.q); if(state.kind!=='ALL')p.set('kind',state.kind); if(state.cctvOnly)p.set('cctv','1'); if(state.sort!=='name')p.set('sort',state.sort); if(state.place!=='ALL')p.set('place',state.place); if(state.oper!=='ALL')p.set('oper',state.oper);
    var qs=p.toString(); try{ history.replaceState(null,'', location.pathname+(qs?'?'+qs:'')+(location.hash||'')); }catch(e){} }
  function apply(reset){ VIEW=sortList(ITEMS.filter(match)); if(reset!==false) render(true); countEl.textContent=VIEW.length.toLocaleString('ko-KR'); chipStates(); syncUrl();
    var rl=document.getElementById('resultLabel'); if(rl) rl.textContent = state.kind==='놀이시설' ? '어린이놀이시설' : (state.kind==='ALL' ? '어린이보호구역·놀이시설' : '어린이보호구역');
    if(afEl) afEl.textContent = ((state.q||state.kind!=='ALL'||state.cctvOnly||state.place!=='ALL'||state.oper!=='ALL') ? ('전체 '+ITEMS.length.toLocaleString('ko-KR')+'곳 중 '+VIEW.length.toLocaleString('ko-KR')+'곳 표시') : '공공데이터포털 · 어린이보호구역표준데이터 + 행정안전부 어린이놀이시설정보서비스'); }
  function loadFromUrl(){ var p=new URLSearchParams(location.search); if(p.get('q')){ state.q=p.get('q'); qEl.value=state.q; } if(p.get('kind')) state.kind=p.get('kind'); if(p.get('cctv')==='1') state.cctvOnly=true; if(p.get('sort')) state.sort=p.get('sort'); if(p.get('place')) state.place=p.get('place'); if(p.get('oper')) state.oper=p.get('oper'); }
  function openDetail(it){
    cur=it; var dlg=$('#detail'); $('#dName').textContent=it.n;
    var b=$('#dBadges'); b.textContent=''; b.appendChild(el('span','badge '+(KIND_CLS[kindKey(it)]||'k-sz-etc'), (it.k==="p"?'🧸 ':'🚸 ')+kindNm(it)));
    if(it.k==="z") b.appendChild(el('span','badge '+(it.cy==="Y"?'sz':'ghost'), cctvTxt(it)));
    var lat=it.lat?Number(it.lat).toFixed(6):'-', lng=it.lng?Number(it.lng).toFixed(6):'-';
    var rows;
    if(it.k==="p"){ rows=[["시설 구분","어린이놀이시설"],["설치장소",it.place||"-"],["도로명주소",it.a||"-"],["지번주소",it.jb||"-"],["행정동",it.rgn||"-"],["위도·경도",lat+", "+lng],["실내·실외",it.ino||"-"],["설치 의무",it.duty||"-"],["공공·민간",it.pub||"-"],["운영 상태",it.oper||"-"],["설치일",it.instl||"-"],["관리번호",it.sn||"-"]]; }
    else { rows=[["시설종류", it.kd||"-"],["대상시설명", it.n],["도로명주소", it.a||"-"],["지번주소", it.jb||"-"],["위도·경도", lat+", "+lng],["관할경찰서", it.pol||"미등록"],["관리기관", it.org||"-"],["CCTV 설치여부", it.cy==="Y"?"설치":"미설치"],["CCTV 설치대수", it.cy==="Y" ? (it.cn ? num(it.cn)+"대" : "대수 미상") : "0대"],["보호구역 도로폭", it.w ? it.w+"m" : "-"],["어린이보호구역 지정여부", it.zy==="Y"?"지정":(it.zy==="N"?"미지정":"표준데이터 참조")],["데이터 기준일", it.ref||"-"]]; }
    var info=$('#dInfo'); info.textContent=''; rows.forEach(function(r){ var tr=document.createElement('tr'); tr.appendChild(el('th','',r[0])); tr.appendChild(el('td','',String(r[1]))); info.appendChild(tr); });
    var qq=encodeURIComponent((it.n+' '+(it.a||'')).trim()); $('#dMapN').href='https://map.naver.com/p/search/'+qq; $('#dMapK').href='https://map.kakao.com/link/search/'+qq;
    var dfav=$('#dFav'); if(dfav){ dfav.setAttribute('data-fav-toggle', it.i); dfav.setAttribute('data-fav-type', FAV_TYPE); dfav.setAttribute('data-fav-off','☆ 찜하기'); if(window.AStore) AStore.syncFavButtons(dlg); }
    if(dlg.showModal){ if(!dlg.open) dlg.showModal(); } else dlg.setAttribute('open','');
    try{ history.replaceState(null,'', location.pathname+location.search+'#'+encodeURIComponent(it.i)); }catch(e){}
  }
  function closeDetail(){ var dlg=$('#detail'); if(dlg.open) dlg.close(); try{ history.replaceState(null,'', location.pathname+location.search); }catch(e){} }
  function openByHash(){ var h=decodeURIComponent((location.hash||'').slice(1)); if(!h) return false; for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===h){ openDetail(ITEMS[i]); return true; } return false; }
  window.AOpenDetailById=function(id){ for(var i=0;i<ITEMS.length;i++) if(String(ITEMS[i].i)===String(id)){ openDetail(ITEMS[i]); return true; } return false; };
  function wire(){
    qEl.addEventListener('input', function(){ state.q=qEl.value.trim(); apply(); });
    sortEl.addEventListener('change', function(){ state.sort=sortEl.value; apply(); });
    if(cctvEl) cctvEl.addEventListener('change', function(){ state.cctvOnly=cctvEl.checked; apply(); });
    document.querySelectorAll('.fbtn[data-kind]').forEach(function(btn){ btn.addEventListener('click', function(){ state.kind=btn.getAttribute('data-kind'); apply(); }); });
    document.querySelectorAll('.pbtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.place=btn.getAttribute('data-place'); apply(); }); });
    document.querySelectorAll('.obtn').forEach(function(btn){ btn.addEventListener('click', function(){ state.oper=btn.getAttribute('data-oper'); apply(); }); });
    resetEl.addEventListener('click', function(){ state.q=''; state.kind='ALL'; state.cctvOnly=false; state.sort='name'; state.place='ALL'; state.oper='ALL'; qEl.value=''; apply(); });
    moreEl.addEventListener('click', function(){ render(false); });
    $('#dClose').addEventListener('click', closeDetail);
    $('#dFav').addEventListener('click', function(){ if(cur) toggleFav(cur); });
    var dlg=$('#detail'); dlg.addEventListener('click', function(e){ if(e.target===dlg) closeDetail(); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&dlg.open) closeDetail(); });
    window.addEventListener('hashchange', openByHash);
    window.addEventListener('ageo', function(){ if(state.sort==='dist') apply(); });
    bindClear();
  }
  function init(){ wire(); fetch('/data/safety/'+encodeURIComponent(CFG.slug)+'.json').then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(d){ ITEMS=d.items||[]; ITEMS.forEach(function(it){ it._hay=hay(it); }); if(skelEl) skelEl.style.display='none'; loadFromUrl(); apply(); openByHash(); }).catch(function(err){ if(skelEl) skelEl.style.display='none'; var le=$('#loading'); if(le){ le.style.display='block'; le.textContent='어린이보호구역 목록을 불러오지 못했습니다. ('+err.message+')'; } }); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def build_safety(coords, ordered_slugs, today) -> dict:
    doc = _load(SAFETY_EXTRA, {}) or {}
    raw_zones = doc.get("zones", []) or []
    raw_plays = doc.get("playgrounds", []) or []
    meta = _load(ROOT / "data" / "safety_meta.json", {}) or {}
    for d in (SAFETY_DIR, D_SAFETY):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    by_slug = defaultdict(list)
    for z in raw_zones:
        slug = z.get("slug")
        if slug not in coords:
            continue
        by_slug[slug].append({"k": "z", "i": z["i"], "n": z["n"], "kd": z["kd"], "a": z.get("a", ""), "jb": z.get("jb", ""),
                              "lat": z["lat"], "lng": z["lng"], "org": z.get("org", ""), "pol": z.get("pol", ""),
                              "cy": z.get("cy", "N"), "cn": z.get("cn"), "w": z.get("w", ""), "zy": z.get("zy", ""),
                              "ref": z.get("ref", "")})
    for p in raw_plays:
        slug = p.get("slug")
        if slug not in coords:
            continue
        by_slug[slug].append({"k": "p", "i": p["i"], "n": p["n"], "kd": "놀이시설", "a": p.get("a", ""), "jb": p.get("jb", ""),
                              "lat": p.get("lat") or 0, "lng": p.get("lng") or 0,
                              "place": p.get("place", ""), "duty": p.get("duty", ""), "pub": p.get("pub", ""),
                              "oper": p.get("oper", ""), "ino": p.get("ino", ""), "instl": p.get("instl", ""),
                              "rgn": p.get("rgn", ""), "sn": p.get("sn", "")})

    stats = {}
    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        zz = [x for x in arr if x["k"] == "z"]
        cc = Counter(_safety_kind(x["kd"]) for x in zz)
        cctv_zones = sum(1 for x in zz if x["cy"] == "Y")
        cctv_n = sum((x.get("cn") or 0) for x in zz if x["cy"] == "Y")
        stats[slug] = {"slug": slug, "count": len(arr), "z": len(zz), "p": len(arr) - len(zz),
                       "cctv": cctv_zones, "cn": cctv_n, "elem": cc.get("초등학교", 0), "kids": cc.get("유치원", 0),
                       "day": cc.get("어린이집", 0), "spec": cc.get("특수학교", 0), "etc": cc.get("기타", 0)}

    for slug in ordered_slugs:
        arr = by_slug.get(slug, [])
        st = stats[slug]
        sido, sigungu = slug.split("-", 1)
        arr_sorted = sorted(arr, key=lambda x: (SAFETY_KIND_ORDER.get(_safety_kind(x["kd"]) if x["k"] == "z" else "놀이시설", 9), x["n"]))
        payload = {"slug": slug, "sido": sido, "sigungu": sigungu, "count": len(arr), "z": st["z"], "p": st["p"],
                   "cctv": st["cctv"], "cn": st["cn"], "lat": coords[slug]["lat"], "lng": coords[slug]["lng"],
                   "updated": today, "playgrounds": bool(raw_plays), "items": arr_sorted}
        (D_SAFETY / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # 2026-12-31 SEO — 정적 시설 이름 목록(상위 20곳 · 해시 상세 링크) + 조건부 빈 결과 문구
        ssr_rows = [(x["n"], x["i"], " · ".join(v for v in [x.get("kd") or "어린이보호구역", x.get("a") or ""] if v)) for x in arr_sorted]
        ssr_block, empty_html = base.ssr_region_block("safety", slug, sigungu, "어린이보호구역·놀이시설", ssr_rows,
                                                      "조건에 맞는 어린이보호구역·어린이놀이시설이 없습니다.", "검색어나 시설종류·설치장소 필터를 바꿔 보세요.")

        plays = [x for x in arr if x["k"] == "p"]
        plc = Counter((x.get("place") or "기타") for x in plays)
        top_places = [pn for pn, _ in plc.most_common(8)]
        oper_cnt = Counter((x.get("oper") or "-") for x in plays)
        kind_btns = [f'<button type="button" class="fbtn active" data-kind="ALL" aria-pressed="true">전체 <small>{len(arr):,}</small></button>']
        for kd, nm in SAFETY_KINDS:
            cnt = {"초등학교": st["elem"], "유치원": st["kids"], "어린이집": st["day"], "특수학교": st["spec"], "기타": st["etc"]}[kd]
            if cnt:
                kind_btns.append(f'<button type="button" class="fbtn" data-kind="{E(kd)}" aria-pressed="false">{E(nm)} <small>{cnt:,}</small></button>')
        if st["p"]:
            kind_btns.append(f'<button type="button" class="fbtn" data-kind="놀이시설" aria-pressed="false">🧸 놀이시설 <small>{st["p"]:,}</small></button>')
        play_place_btns = [f'<button type="button" class="fbtn pbtn active" data-place="ALL" aria-pressed="true">전체 <small>{len(plays):,}</small></button>']
        for pn in top_places:
            play_place_btns.append(f'<button type="button" class="fbtn pbtn" data-place="{E(pn)}" aria-pressed="false">{E(pn)} <small>{plc[pn]:,}</small></button>')
        rest_places = sum(v for k, v in plc.items() if k not in top_places)
        if rest_places:
            play_place_btns.append(f'<button type="button" class="fbtn pbtn" data-place="__etc" aria-pressed="false">기타 {len(plc) - len(top_places)}종 <small>{rest_places:,}</small></button>')
        play_oper_btns = [f'<button type="button" class="fbtn obtn active" data-oper="ALL" aria-pressed="true">전체 <small>{len(plays):,}</small></button>']
        for onm, oc in sorted(oper_cnt.items(), key=lambda kv: (0 if kv[0] == "운영" else 1, kv[0])):
            play_oper_btns.append(f'<button type="button" class="fbtn obtn" data-oper="{E(onm)}" aria-pressed="false">{E(onm)} <small>{oc:,}</small></button>')
        rate = (st["cctv"] / st["z"] * 100) if st["z"] else 0
        kpis = f'<div class="kpi"><div class="num">{st["z"]:,}</div><div class="lbl">🚸 어린이보호구역</div></div>'
        kpis += f'<div class="kpi"><div class="num">{st["cctv"]:,}</div><div class="lbl">CCTV 설치 구역 ({rate:.0f}%)</div></div>'
        kpis += f'<div class="kpi"><div class="num">{st["cn"]:,}</div><div class="lbl">CCTV 설치 대수</div></div>'
        kpis += f'<div class="kpi"><div class="num">{st["elem"]:,} · {st["kids"]:,} · {st["day"]:,}</div><div class="lbl">초등학교 · 유치원 · 어린이집</div></div>'
        if st["p"]:
            kpis += f'<div class="kpi"><div class="num">{st["p"]:,}</div><div class="lbl">🧸 어린이놀이시설</div></div>'
        related = _regions_related(slug, sido, ordered_slugs, stats, "/safety/", lambda d: f'{d["count"]:,}곳', coords)
        h1 = f"{sigungu} 어린이보호구역·어린이놀이시설" if st["p"] else f"{sigungu} 어린이보호구역·스쿨존"
        play_summary = ""
        if st["p"]:
            top_txt = " · ".join(f"{E(pn)} {plc[pn]:,}" for pn in top_places[:4])
            play_summary = f" 어린이놀이시설은 {st['p']:,}곳이며 설치장소는 {top_txt} 순입니다."
            if oper_cnt.get("이용금지"):
                play_summary += f" 이 중 이용금지 {oper_cnt['이용금지']:,}곳입니다."
        summary = ((f"{E(sido)} {E(sigungu)}에는 어린이보호구역(스쿨존)이 {st['z']:,}곳 있습니다. 이 가운데 {st['cctv']:,}곳( {rate:.0f}% )에 CCTV가 설치되어 있으며 모두 {st['cn']:,}대입니다. "
                    f"대상시설은 초등학교 {st['elem']:,} · 유치원 {st['kids']:,} · 어린이집 {st['day']:,} · 특수학교 {st['spec']:,}곳이며, 시설별로 관할경찰서·보호구역 도로폭·위경도를 함께 볼 수 있습니다."
                    + play_summary) if st["z"] else
                   (f"{E(sido)} {E(sigungu)}에는 등록된 어린이보호구역이 없습니다." + (f" 어린이놀이시설 {st['p']:,}곳은 아래에서 볼 수 있습니다." if st["p"] else " 다른 지역을 선택해 주세요.")))
        title = (f"{h1} (스쿨존 {st['z']:,}곳 · 놀이시설 {st['p']:,}곳)" if st["p"] else f"{h1} (어린이보호구역 {st['z']:,}곳 · CCTV {st['cctv']:,}곳)") + f" | {BRAND}"
        desc = (f"{sido} {sigungu} 어린이보호구역 {st['z']:,}곳의 CCTV 설치 여부·대수, 관할경찰서, 보호구역 도로폭, 위치 좌표."
                + (f" 어린이놀이시설 {st['p']:,}곳의 설치장소·설치일·운영상태·좌표도 함께." if st["p"] else "")
                + " 초등학교·유치원·어린이집 스쿨존을 내 위치 기준 가까운 순으로 확인하세요.")
        cfg = json.dumps({"slug": slug, "sido": sido, "sigungu": sigungu, "lat": coords[slug]["lat"], "lng": coords[slug]["lng"],
                          "places": top_places}, ensure_ascii=False)
        crumbs = [("홈", "/"), ("안전·놀이터", "/safety/"), (sigungu, "")]
        play_note = "" if raw_plays else f'<p class="sz-note">🧸 {SAFETY_PLAY_NOTE}</p>'
        body = (
            base.top_html(crumbs, active="safety", tab="safety", loc_region=slug, today=today, loc_base="/safety/", loc_text="안전·놀이터 보기")
            + f"""
<header class="region-head">
  <h1>{E(h1)} <span class="h1-sub">🚸 스쿨존 {st['z']:,}곳 · CCTV 설치 {st['cctv']:,}곳 · {st['cn']:,}대{(' · 🧸 놀이시설 ' + format(st['p'], ',') + '곳') if st['p'] else ''}</span></h1>
  <p class="summary">{summary}</p>
</header>
<div class="kpis">
  {kpis}
</div>
<section class="controls card" aria-label="어린이보호구역·어린이놀이시설 검색과 필터">
  <div class="csearch"><span class="bs-ic">{base.SEARCH_ICON}</span>
    <input id="q" type="search" placeholder="시설명·주소·설치장소 검색 (예: 초등학교, 유치원, 주택단지, 목포경찰서)" autocomplete="off" aria-label="어린이보호구역·어린이놀이시설 시설명·주소 검색">
    <button type="button" class="bs-clear" data-clear="q" aria-label="검색어 지우기">×</button></div>
  <div class="ctl-row">
    <select id="sort" aria-label="정렬"><option value="name">이름순</option><option value="dist">📍 내 위치 가까운 순</option><option value="cctv">CCTV 많은 순</option></select>
    <span id="cctvWrap"><label class="toggle sz-toggle"><input type="checkbox" id="cctvOnly"> 📹 CCTV 설치 구역만</label></span>
    <button type="button" class="creset" id="resetBtn" hidden>필터 초기화</button>
  </div>
  <div class="chiprow" role="group" aria-label="시설종류 필터"><span class="chip-l">시설종류</span>
    {"".join(kind_btns)}
  </div>
  <div class="chiprow sz-sub" id="playFilters" role="group" aria-label="어린이놀이시설 설치장소 필터" hidden><span class="chip-l">설치장소</span>
    {"".join(play_place_btns)}
  </div>
  <div class="chiprow sz-sub" id="playOper" role="group" aria-label="어린이놀이시설 운영상태 필터" hidden><span class="chip-l">운영상태</span>
    {"".join(play_oper_btns)}
  </div>
</section>
<div class="result-bar"><span><span id="resultLabel">어린이보호구역·놀이시설</span> <strong id="resultCount">{len(arr):,}</strong>곳</span><span class="note" id="activeFilters">공공데이터포털 · 어린이보호구역표준데이터 + 행정안전부 어린이놀이시설정보서비스</span></div>
<div class="loading" id="loading" style="display:none"></div>
{ssr_block}
<div class="list" id="skeleton" aria-hidden="true">{base.skeleton_cards(6)}</div>
<div class="list" id="list"></div>
{empty_html}
<button type="button" class="more-btn" id="more" style="display:none"></button>
{play_note}
<section class="card" aria-label="어린이보호구역·어린이놀이시설 안내">
  <h2 style="margin-top:0">어린이보호구역·어린이놀이시설 읽는 법</h2>
  <details class="guide"><summary>CCTV·도로폭·관할경찰서 안내 <span>펼쳐 보기</span></summary>
    <ul>
      <li><b>어린이보호구역(스쿨존)</b>은 지방자치단체가 산업통상·어린이 보호를 위해 지정한 구역으로, 전국어린이보호구역표준데이터(지자체 제출, 기준일 반기 갱신)를 기준으로 합니다.</li>
      <li><b>CCTV 설치여부·설치대수</b>는 지자체가 신고한 값입니다. 설치여부가 'Y'여도 설치대수가 비어 있는 경우가 있어 '설치(대수 미상)'로 표시합니다.</li>
      <li><b>보호구역 도로폭</b>은 보호구역으로 지정·관리되는 도로의 폭(미터)이며, '6~15'처럼 범위로 제공되는 구역도 있습니다.</li>
      <li><b>관할경찰서·관리기관</b> 정보와 위경도 좌표를 함께 제공하므로, 상세 화면에서 네이버 지도·카카오맵으로 위치를 바로 확인할 수 있습니다.</li>
      <li>학교·유치원 탭의 카드에 <b>🚸 어린이보호구역 · CCTV N대</b> 배지가 붙으면 그 학교·유치원과 연결된 스쿨존이 있다는 뜻입니다.</li>
    </ul>
  </details>
  <details class="guide"><summary>어린이놀이시설(놀이터) 안내 <span>펼쳐 보기</span></summary>
    <ul>
      <li><b>어린이놀이시설</b>은 행정안전부 어린이놀이시설 안전관리시스템에 등록된 전국 85,547곳입니다(원본 85,549행 중 중복 2행 정리).</li>
      <li><b>설치장소</b>: 주택단지·도시공원·유치원·학교·어린이집·놀이제공영업소 등. 시설종류 칩에서 <b>🧸 놀이시설</b>을 고르면 설치장소·운영상태로 다시 걸러 볼 수 있습니다.</li>
      <li><b>설치 의무</b>는 어린이놀이시설 안전관리법상 의무 설치 대상인지(의무/비의무), <b>공공·민간</b>은 설치·관리 주체 구분입니다.</li>
      <li><b>운영 상태</b>가 '이용금지'인 시설은 안전점검·정비 등으로 현재 이용이 제한된 곳입니다. 방문 전 현장 안내를 확인하세요.</li>
      <li><b>설치일</b>·<b>실내·실외</b>·관리번호를 상세 화면에서 확인할 수 있습니다.</li>
    </ul>
  </details>
  <div class="tab-cta"><a href="/schools/{slug}.html">🏫 {E(sigungu)} 학교·급식 보기</a><a href="/kids/{slug}.html">🌱 {E(sigungu)} 유치원 보기</a></div>
</section>
{related}
<p class="note" style="margin-top:22px;">* 어린이보호구역(스쿨존)·어린이놀이시설 정보는 공공데이터포털(전국어린이보호구역표준데이터 · 행정안전부_전국어린이놀이시설정보서비스) 기준입니다. 보호구역 지정·해제와 CCTV 설치, 놀이시설 운영 상태는 지자체 사정에 따라 달라질 수 있으니, 실제 운영은 관할 지자체·경찰서에 확인해 주세요.</p>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <div class="dlg-bar"><button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button></div>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-tools"><button type="button" class="act-btn fav" id="dFav" aria-pressed="false">☆ 찜하기</button></div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <div class="dlg-actions">
      <a class="btn ghost" id="dMapN" target="_blank" rel="noopener">🟢 네이버 지도</a>
      <a class="btn ghost" id="dMapK" target="_blank" rel="noopener">🟡 카카오맵</a>
    </div>
    <p class="dlg-note">* 어린이보호구역은 전국어린이보호구역표준데이터(지자체 신고값), 어린이놀이시설은 행정안전부_전국어린이놀이시설정보서비스 기준입니다.</p>
  </div>
</dialog>
<script>window.__SAFETY__ = {cfg};</script>
<script>{SAFETY_JS}</script>
"""
            + base.footer_html(today, active="safety")
        )
        ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "안전·놀이터", "item": f"{SITE}/safety/"},
            {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE}/safety/{slug}.html"}]}
        (SAFETY_DIR / f"{slug}.html").write_text(base.page_shell(title, desc, f"{SITE}/safety/{slug}.html", body, json_ld=ld), encoding="utf-8")

    reg_rows = []
    for slug in ordered_slugs:
        st = stats[slug]
        c = coords[slug]
        sido, sigungu = slug.split("-", 1)
        reg_rows.append({"slug": slug, "sido": sido, "sigungu": sigungu, "n": st["count"], "z": st["z"], "p": st["p"],
                         "cctv": st["cctv"], "cn": st["cn"], "elem": st["elem"], "kids": st["kids"], "day": st["day"],
                         "spec": st["spec"], "etc": st["etc"], "lat": c["lat"], "lng": c["lng"]})
    total_z = sum(r["z"] for r in reg_rows)
    total_cctv = sum(r["cctv"] for r in reg_rows)
    total_cn = sum(r["cn"] for r in reg_rows)
    total_p = sum(r["p"] for r in reg_rows)
    kinds_all = {k: sum(r[k] for r in reg_rows) for k in ("elem", "kids", "day", "spec", "etc")}
    (DATA / "safety_index.json").write_text(json.dumps({"v": 1, "generated": today, "total": sum(r["n"] for r in reg_rows),
                                                        "zones": total_z, "cctv": total_cctv, "cctv_n": total_cn, "playgrounds": total_p,
                                                        "by_kind": kinds_all, "regions": reg_rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    counts = {r["slug"]: r["n"] for r in reg_rows}
    rate_all = (total_cctv / total_z * 100) if total_z else 0
    # 시·도별 CCTV·놀이시설 보유 현황
    sido_rows = []
    by_sido = defaultdict(lambda: {"z": 0, "cctv": 0, "cn": 0, "p": 0})
    for r in reg_rows:
        b = by_sido[r["sido"]]
        b["z"] += r["z"]
        b["cctv"] += r["cctv"]
        b["cn"] += r["cn"]
        b["p"] += r["p"]
    for sido in sorted(by_sido, key=lambda x: (SIDO_ORDER.index(x) if x in SIDO_ORDER else 99, x)):
        b = by_sido[sido]
        if not b["z"] and not b["p"]:
            continue
        sido_rows.append(f'<tr><td><b>{E(sido)}</b></td><td>{b["z"]:,}</td><td>{b["cctv"]:,}</td><td>{b["cctv"] / b["z"] * 100:.0f}%</td><td>{b["cn"]:,}대</td><td>{b["p"]:,}</td></tr>')
    cctv_table = ('<section><div class="sec-head"><h2>시·도별 스쿨존·CCTV·놀이시설 보유 현황</h2><span class="sub">전국어린이보호구역표준데이터 · 행정안전부 어린이놀이시설정보서비스</span></div>'
                  '<div style="overflow-x:auto"><table class="sztbl"><thead><tr><th>시·도</th><th>어린이보호구역</th><th>CCTV 설치 구역</th><th>설치율</th><th>CCTV 대수</th><th>어린이놀이시설</th></tr></thead>'
                  f'<tbody>{"".join(sido_rows)}</tbody></table></div></section>')
    pmeta = _load(ROOT / "data" / "safety_meta.json", {}) or {}
    p_place = pmeta.get("playgrounds_by_place", {}) or {}
    p_oper = pmeta.get("playgrounds_by_oper", {}) or {}
    p_duty = pmeta.get("playgrounds_by_duty", {}) or {}
    p_pub = pmeta.get("playgrounds_by_pub", {}) or {}
    p_ino = pmeta.get("playgrounds_by_ino", {}) or {}
    p_raw = int(pmeta.get("playgrounds_raw_rows") or total_p)
    p_top_txt = " · ".join(f"{E(k)} {v:,}" for k, v in list(p_place.items())[:5])
    p_oper_no = int(p_oper.get("이용금지", 0))
    play_note = ("" if total_p else f'<p class="sz-note">🧸 {SAFETY_PLAY_NOTE}</p>')
    hero = (f'<p class="eyebrow">전국 어린이보호구역(스쿨존)·어린이놀이시설 아카이브 · 공공데이터포털</p>'
            f'<h1>우리 동네 어린이보호구역·놀이시설,<br>CCTV·도로폭·관할경찰서 한눈에</h1>'
            f'<p class="lead">전국 <b class="num">{total_z:,}곳</b> 어린이보호구역(스쿨존)의 CCTV 설치 여부와 대수, 관할경찰서, 보호구역 도로폭, 위경도를 시·군·구별로 정리했습니다. '
            f'CCTV가 설치된 구역은 <b class="num">{total_cctv:,}곳</b>({rate_all:.0f}%), CCTV는 모두 <b class="num">{total_cn:,}대</b>입니다. '
            f'행정안전부에 등록된 <b class="num">{total_p:,}곳</b> 어린이놀이시설(놀이터)도 같은 탭에서 설치장소·설치일·운영상태·좌표까지 볼 수 있습니다. '
            f'학교·유치원 탭의 카드에서도 연결된 스쿨존의 <b>🚸 어린이보호구역 · CCTV N대</b> 배지를 바로 볼 수 있습니다.</p>'
            f'<div class="quick-stats num" aria-label="전국 어린이보호구역·어린이놀이시설 통계">'
            f'<span>어린이보호구역 <b>{total_z:,}</b>곳</span><span>CCTV 설치 <b>{total_cctv:,}</b>곳 ({rate_all:.0f}%)</span>'
            f'<span>CCTV <b>{total_cn:,}</b>대</span><span>초등학교 <b>{kinds_all["elem"]:,}</b> · 유치원 <b>{kinds_all["kids"]:,}</b> · 어린이집 <b>{kinds_all["day"]:,}</b></span>'
            f'<span>특수학교 <b>{kinds_all["spec"]:,}</b>곳</span>'
            + (f'<span>어린이놀이시설 <b>{total_p:,}</b>곳</span><span>실내 <b>{int(p_ino.get("실내", 0)):,}</b> · 실외 <b>{int(p_ino.get("실외", 0)):,}</b></span><span>의무 <b>{int(p_duty.get("의무", 0)):,}</b> · 비의무 <b>{int(p_duty.get("비의무", 0)):,}</b></span><span>이용금지 <b>{p_oper_no:,}</b>곳</span>' if total_p else '')
            + '</div>'
            + f'<div class="tab-cta"><a href="/safety/{base.region_slug("전라남도", "목포시")}.html">📍 목포시 어린이보호구역·놀이시설 보기</a></div>')
    faq = [
        ("어린이보호구역(스쿨존) 데이터는 어디서 가져오나요?",
         "<p>공공데이터포털의 <b>전국어린이보호구역표준데이터</b>(지방자치단체 제공)를 받아 정리했습니다. 대상시설명·시설종류·도로명주소·위경도·관할경찰서·CCTV 설치여부·설치대수·보호구역 도로폭·기준일자를 담고 있습니다.</p>"),
        ("학교 카드의 🚸 어린이보호구역 배지는 어떻게 붙나요?",
         "<p>같은 시·군·구 안에서 학교(또는 유치원) 이름과 스쿨존 대상시설명이 같으면 먼저 연결하고, 이름이 다르면 학교 좌표에서 <b>반경 150m 이내</b>의 스쿨존을 찾아 연결합니다. 배지에는 CCTV 설치 대수가 함께 표시되고, 상세 화면에서 관할경찰서·도로폭·좌표를 볼 수 있습니다.</p>"),
        ("CCTV 대수가 비어 있는 구역이 있는 이유는?",
         "<p>지자체가 CCTV 설치여부를 'Y'로 신고했지만 설치대수는 입력하지 않은 구역이 있습니다. 이 경우 <b>설치(대수 미상)</b>으로 표시합니다.</p>"),
        ("어린이놀이시설(놀이터)은 어디서 보나요?",
         (f"<p>행정안전부_전국어린이놀이시설정보서비스(공공데이터포털 15124519)로 <b>전국 어린이놀이시설 {total_p:,}곳</b>을 받아 같은 탭에 넣었습니다(원본 {p_raw:,}행 중 중복 {max(p_raw - total_p, 0)}행 정리). 시·군·구 페이지에서 <b>🧸 놀이시설</b> 칩을 고르면 설치장소·운영상태별로 거를고 놀이시설명·주소·설치일·좌표를 확인할 수 있습니다. 설치장소는 {p_top_txt} 순입니다.</p>" if total_p else
          "<p>어린이놀이시설(놀이터) 정보는 준비 중입니다.</p>")),
        ("어린이놀이시설의 '이용금지'는 무엇인가요?",
         (f"<p>행정안전부 어린이놀이시설 안전관리시스템의 운영 상태가 '이용금지'인 시설은 안전점검·정비 등으로 현재 이용이 제한된 곳입니다. 전국 {p_oper_no:,}곳이 도 있습니다. 방문 전 현장 안내를 확인하세요.</p>" if total_p else "<p>현재 해당 없음.</p>")),
    ]
    sources = [
        "<strong>어린이보호구역(스쿨존):</strong> 전국어린이보호구역표준데이터 (공공데이터포털, data.go.kr/data/15012891/standard.do) — " + f"{total_z:,}곳 (중복 정리)",
        "<strong>CCTV:</strong> 지자체 신고값 — 설치 구역 " + f"{total_cctv:,}곳 ({rate_all:.0f}%) · {total_cn:,}대",
        "<strong>어린이놀이시설:</strong> " + (f"행정안전부_전국어린이놀이시설정보서비스 (공공데이터포털 15124519, data.go.kr/data/15124519/openapi.do) — {total_p:,}곳 (전국 전수 · 실내 {int(p_ino.get('실내', 0)):,} · 실외 {int(p_ino.get('실외', 0)):,} · 의무 {int(p_duty.get('의무', 0)):,} · 공공 {int(p_pub.get('공공', 0)):,} · 이용금지 {p_oper_no:,})" if total_p else "준비 중"),
        "데이터 기준일: " + E(today) + " · 문의: " + E(base.CONTACT_EMAIL),
    ]
    html_text = _index_page(
        tab_key="safety", tab_name="안전·놀이터", basepath="/safety/", label="안전·놀이터",
        hero_html=hero, body_extra=cctv_table + play_note + base.ad_slot("Google AdSense 광고 영역 (안전·놀이터 메인)"),
        counts=counts, ordered_slugs=ordered_slugs, coords=coords,
        fn_count=lambda s: f'{counts.get(s, 0):,}곳', today=today, faq=faq, sources=sources,
        index_path="/data/safety_index.json",
        title=f"안전·놀이터 | {BRAND}",
        desc=f"전국 어린이보호구역(스쿨존) {total_z:,}곳의 CCTV 설치 여부·대수, 관할경찰서, 보호구역 도로폭, 위치 좌표와 어린이놀이시설 {total_p:,}곳의 설치장소·설치일·운영상태를 시·군·구별로. 학교·유치원 카드의 🚸 안전 배지와 연동.",
        near_name="안전·놀이터",
    )
    (SAFETY_DIR / "index.html").write_text(html_text, encoding="utf-8")
    return {"stats": stats, "reg_rows": reg_rows, "totals": {"z": total_z, "cctv": total_cctv, "cn": total_cn, "p": total_p}}


# ---------------------------------------------------------------------------
# 통합 검색 허브 (data/search_hub.json)
# ---------------------------------------------------------------------------
def build_hub(ordered_slugs, coords, today, academy_counts) -> dict:
    schools = _load(DATA / "schools_index.json", {}) or {}
    kids = _load(DATA / "kids_index.json", {}) or {}
    library = _load(DATA / "library_index.json", {}) or {}
    care = _load(DATA / "care_index.json", {}) or {}
    dolbom = _load(DATA / "dolbom_index.json", {}) or {}
    sch_by = {r["slug"]: r for r in schools.get("regions", [])}
    kid_by = {r["slug"]: r for r in kids.get("regions", [])}
    lib_by = {r["slug"]: r for r in library.get("regions", [])}
    car_by = {r["slug"]: r for r in care.get("regions", [])}
    dol_by = {r["slug"]: r for r in dolbom.get("regions", [])}

    regions = []
    for i, slug in enumerate(ordered_slugs):
        sido, sigungu = slug.split("-", 1)
        c = coords[slug]
        regions.append({"slug": slug, "sido": sido, "sigungu": sigungu, "lat": c["lat"], "lng": c["lng"],
                        "a": academy_counts.get(slug, 0), "s": sch_by.get(slug, {}).get("n", 0),
                        "k": kid_by.get(slug, {}).get("n", 0), "l": lib_by.get(slug, {}).get("n", 0), "c": car_by.get(slug, {}).get("n", 0),
                        "d": dol_by.get(slug, {}).get("n", 0)})

    def by_from_c(fn):
        out = []
        for i, slug in enumerate(ordered_slugs):
            v = fn(slug)
            if v:
                out.append([i, v])
        return out

    kw = []
    def add_kw(k, tab, by, total=None):
        if not by:
            return
        kw.append({"k": k, "t": tab, "total": total if total is not None else sum(c for _, c in by), "by": by})

    add_kw("초등학교", "schools", by_from_c(lambda s: sch_by.get(s, {}).get("elem")))
    add_kw("중학교", "schools", by_from_c(lambda s: sch_by.get(s, {}).get("mid")))
    add_kw("고등학교", "schools", by_from_c(lambda s: sch_by.get(s, {}).get("high")))
    add_kw("특수학교", "schools", by_from_c(lambda s: sch_by.get(s, {}).get("spec")))
    add_kw("급식", "schools", by_from_c(lambda s: sch_by.get(s, {}).get("meal")))
    add_kw("학사일정", "schools", by_from_c(lambda s: sch_by.get(s, {}).get("sched")))
    add_kw("유치원", "kids", by_from_c(lambda s: kid_by.get(s, {}).get("n")))
    add_kw("공립유치원", "kids", by_from_c(lambda s: kid_by.get(s, {}).get("pub")))
    add_kw("사립유치원", "kids", by_from_c(lambda s: kid_by.get(s, {}).get("pri")))
    add_kw("도서관", "library", by_from_c(lambda s: lib_by.get(s, {}).get("n")))
    add_kw("공공도서관", "library", by_from_c(lambda s: lib_by.get(s, {}).get("pub")))
    add_kw("작은도서관", "library", by_from_c(lambda s: lib_by.get(s, {}).get("small")))
    add_kw("어린이도서관", "library", by_from_c(lambda s: lib_by.get(s, {}).get("kid")))
    add_kw("체육시설", "care", by_from_c(lambda s: car_by.get(s, {}).get("s")))
    # 🧸 돌봄·아동센터 (전용 탭 /care/) — 유형별 키워드
    add_kw("돌봄", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("n")))
    add_kw("지역아동센터", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("c")))
    add_kw("초등돌봄교실", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("e")))
    add_kw("초등돌봄", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("e")))
    add_kw("방과후돌봄", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("e")))
    add_kw("공동육아나눔터", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("g")))
    add_kw("공동육아", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("g")))
    add_kw("아이돌봄서비스", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("p")))
    add_kw("아이돌봄", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("p")))
    add_kw("틈새돌봄", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("h")))
    add_kw("청소년수련시설", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("t")))
    add_kw("청소년방과후", "dolbom", by_from_c(lambda s: dol_by.get(s, {}).get("t")))

    # 체육 종목 키워드
    sports = _load(ROOT / "data" / "sports_facilities.json", []) or []
    slug_idx = {s: i for i, s in enumerate(ordered_slugs)}
    ft_cnt = defaultdict(Counter)
    for r in sports:
        i = slug_idx.get(r["slug"])
        if i is not None and r["ftype"]:
            ft_cnt[r["ftype"]][i] += 1
    for fname, cnt in sorted(ft_cnt.items(), key=lambda kv: -sum(kv[1].values()))[:18]:
        by = sorted([[i, c] for i, c in cnt.items()], key=lambda x: -x[1])
        add_kw(fname, "care", by)

    # 이름 검색용: 학교·유치원·도서관·돌봄(초등돌봄교실은 학교 이름과 같아 제외)
    # [이름, 지역idx, 상세id] — id는 지역 페이지 상세 모달 딥링크(#id)에 쓴다.
    names = {"schools": [], "kids": [], "library": [], "dolbom": []}
    def _dist_rows(dpath: Path, idkey: str):
        for i, slug in enumerate(ordered_slugs):
            fp = dpath / f"{slug}.json"
            if not fp.exists():
                continue
            try:
                for it in json.loads(fp.read_text(encoding="utf-8")).get("items", []):
                    yield i, it
            except Exception:
                continue
    for i, it in _dist_rows(D_SCHOOLS, "i"):
        if it.get("n"):
            names["schools"].append([it["n"], i, it.get("i", "")])
    for i, it in _dist_rows(D_KIDS, "i"):
        if it.get("n"):
            names["kids"].append([it["n"], i, it.get("i", "")])
    for i, it in _dist_rows(D_LIB, "idx"):
        if it.get("n"):
            names["library"].append([it["n"], i, it.get("idx")])
    for i, it in _dist_rows(D_DOLBOM, "i"):
        if it.get("k") != "e" and it.get("n"):
            names["dolbom"].append([it["n"], i, it.get("i", "")])

    hub = {"v": 1, "generated": today, "totals": {"a": sum(r["a"] for r in regions), "s": sum(r["s"] for r in regions),
                                                   "k": sum(r["k"] for r in regions), "l": sum(r["l"] for r in regions),
                                                   "c": sum(r["c"] for r in regions), "d": sum(r["d"] for r in regions)},
           "regions": regions, "kw": kw, "names": names}
    (DATA / "search_hub.json").write_text(json.dumps(hub, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"  search_hub.json {(DATA / 'search_hub.json').stat().st_size / 1024:.0f}KB · kw {len(kw)} · names {sum(len(v) for v in names.values()):,}")
    return hub


# ---------------------------------------------------------------------------
# 홈 탭 카드
# ---------------------------------------------------------------------------
def tab_cards_html(counts: dict) -> str:
    cards = [
        ("dolbom", "/care/", "🧸", "돌봄·아동센터",
         f"전국 돌봄·아동센터 {counts.get('dolbom', 0):,}곳", "지역아동센터·초등돌봄교실·공동육아나눔터·틈새돌봄"),
        ("schools", "/schools/", "🏫", "학교·급식·학사",
         f"전국 초·중·고 {counts.get('schools', 0):,}곳", "오늘 급식 식단·학사일정·학부모 안내"),
        ("kids", "/kids/", "🐥", "유치원",
         f"전국 유치원 {counts.get('kids', 0):,}곳", "정원·원아·통학차량·방과후 과정"),
        ("library", "/library/", "📚", "도서관·열람실",
         f"전국 도서관 {counts.get('library', 0):,}곳", "운영시간·휴관일·열람석·장서"),
        ("safety", "/safety/", "🚸", "안전·놀이터",
         (f"전국 스쿨존 {counts.get('safety_zones', counts.get('safety', 0)):,}곳 · 놀이시설 {counts.get('safety_play', 0):,}곳"
          if counts.get("safety_play") else f"전국 스쿨존 {counts.get('safety', 0):,}곳"),
         "어린이보호구역 CCTV·관할경찰서·도로폭 + 어린이놀이시설 설치장소·설치일·운영상태"),
    ]
    out = []
    for key, href, icon, name, num, desc in cards:
        out.append(f'<a class="tabcard" href="{href}"><span class="tc-t"><span aria-hidden="true">{icon}</span>{E(name)}</span>'
                   f'<span class="tc-n num">{E(num)}</span><span class="tc-d">{E(desc)}</span></a>')
    return ('<section aria-label="다른 탭 바로가기"><div class="sec-head"><h2>우리동네 교육·돌봄·안전 한눈에</h2>'
            '<span class="sub">학원 말고도 돌봄·아동센터·학교·유치원·도서관·어린이보호구역까지 한 사이트에서 · '
            f'⚽ <a href="/care-sports/">체육시설 {counts.get("care", 0):,}곳</a>은 따로 보기</span></div>'
            f'<div class="tabgrid">{"".join(out)}</div></section>')


def compute_counts() -> dict:
    out = {}
    for key, fn in (("schools", "schools_index.json"), ("kids", "kids_index.json"), ("library", "library_index.json"),
                    ("care", "care_index.json"), ("dolbom", "dolbom_index.json"), ("safety", "safety_index.json")):
        d = _load(DATA / fn, {}) or {}
        out[key] = d.get("total", 0)
        if key == "safety":
            out["safety_zones"] = d.get("zones", out[key])
            out["safety_play"] = d.get("playgrounds", 0)
    return out


# ---------------------------------------------------------------------------
# build_all
# ---------------------------------------------------------------------------
def build_all(coords, ordered_slugs, today, academy_counts) -> list[str]:
    print("통합 탭 빌드: /care(돌봄) /schools /kids /library /care-sports(체육) /safety(안전·놀이터) ...")
    build_schools(coords, ordered_slugs, today)
    build_kids(coords, ordered_slugs, today)
    build_library(coords, ordered_slugs, today)
    build_dolbom(coords, ordered_slugs, today)
    build_care(coords, ordered_slugs, today)
    build_safety(coords, ordered_slugs, today)
    build_hub(ordered_slugs, coords, today, academy_counts)
    urls = []
    for path in ("/care/", "/schools/", "/kids/", "/library/", "/care-sports/", "/safety/"):
        urls.append(f"{SITE}{path}")
        for slug in ordered_slugs:
            urls.append(f"{SITE}{path}{slug}.html")
    return urls
