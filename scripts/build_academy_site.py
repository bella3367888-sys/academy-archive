#!/usr/bin/env python3
"""Academy Archive 정적 사이트 빌더.

입력
  data/academies.json (없으면 data/academies.json.gz)  — 학원 1곳 = 1레코드

출력 (dist/)
  index.html                         메인: 전국 통계 · 시도/시군구 검색 · 대표 지역
  region/{sido}-{sigungu}.html        시·군·구별 정적 페이지 (235곳)
  data/{slug}.json                   지역별 경량 JSON (페이지에서 실시간 검색·필터·정렬·상세)
  about.html, privacy.html, 404.html
  sitemap.xml, robots.txt

Cloudflare Pages 파일 한도(20,000개) 안에 넉넉히 들어온다(약 480개).
더미 광고 박스 / 가짜 제휴 링크 / example.com 이메일은 출력하지 않는다
(ADSENSE_CLIENT 가 비어 있으면 광고 영역 자체를 넣지 않는다).
"""
from __future__ import annotations

import gzip
import html
import json
import os
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

SITE_URL = os.environ.get("SITE_URL", "https://academy-archive-34d.pages.dev").strip().rstrip("/")
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT", "").strip()
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "champ8@naver.com").strip()
DATA_JSON = Path("data/academies.json")
DATA_GZ = Path("data/academies.json.gz")
DIST_DIR = Path("dist")
REGION_DIR = DIST_DIR / "region"
DATA_DIR = DIST_DIR / "data"

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]

FEATURED_REGIONS = [
    ("서울특별시", "강남구"),
    ("서울특별시", "서초구"),
    ("서울특별시", "송파구"),
    ("경기도", "수원시"),
    ("경기도", "성남시"),
    ("부산광역시", "해운대구"),
    ("대구광역시", "수성구"),
    ("광주광역시", "북구"),
    ("전라남도", "목포시"),
    ("전라남도", "무안군"),
    ("대전광역시", "서구"),
    ("제주특별자치도", "제주시"),
]

CAT_CLASS = {
    "예체능": "cat-art",
    "입시·보습": "cat-study",
    "외국어·국제화": "cat-lang",
    "영어·수학": "cat-math",
    "직업·자격": "cat-job",
    "코딩·컴퓨터": "cat-it",
    "기타": "cat-etc",
}


def ad_slot(label: str) -> str:
    """ADSENSE_CLIENT 가 설정된 경우에만 광고 자리를 출력한다."""
    if not ADSENSE_CLIENT:
        return ""
    return f'<div class="ad-slot">{html.escape(label)}</div>'


def adsense_head_tag() -> str:
    if not ADSENSE_CLIENT:
        return ""
    return (
        '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
        f'?client={html.escape(ADSENSE_CLIENT)}" crossorigin="anonymous"></script>'
    )


def slugify(text: str) -> str:
    return re.sub(r"[^0-9a-zA-Z가-힣]+", "-", text).strip("-")


def region_slug(sido: str, sigungu: str) -> str:
    return slugify(f"{sido}-{sigungu}")


def fmt_won(v: int) -> str:
    return f"{v:,}원"


def load_data() -> list[dict]:
    if DATA_JSON.exists():
        return json.loads(DATA_JSON.read_text(encoding="utf-8"))
    if DATA_GZ.exists():
        with gzip.open(DATA_GZ, "rt", encoding="utf-8") as f:
            return json.load(f)
    raise SystemExit("data/academies.json(.gz) 이 없습니다. scripts/build_dataset.py 를 먼저 실행하세요.")


# ---------------------------------------------------------------------------
# 공통 스타일
# ---------------------------------------------------------------------------
COMMON_CSS = """
  :root {
    --bg: #f7f4ee;
    --card: #ffffff;
    --ink: #1b211d;
    --muted: #666d66;
    --soft: #8a9089;
    --forest: #1f3a2e;
    --forest-2: #2d5642;
    --gold: #b3833f;
    --gold-soft: #f3e7d3;
    --border: #e3ded3;
    --chip: #f1ede4;
    --shadow: 0 1px 2px rgba(27,33,29,.05), 0 8px 24px rgba(27,33,29,.05);
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "Noto Sans KR", "Malgun Gothic", sans-serif;
    background: var(--bg);
    color: var(--ink);
    margin: 0;
    line-height: 1.65;
    -webkit-font-smoothing: antialiased;
    word-break: keep-all;
  }
  a { color: inherit; }
  .wrap { max-width: 1040px; margin: 0 auto; padding: 0 18px; }
  .site-header {
    position: sticky; top: 0; z-index: 20;
    background: rgba(247,244,238,.92);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
  }
  .header-inner { display: flex; align-items: center; justify-content: space-between; height: 60px; gap: 12px; }
  .brand { font-size: 18px; font-weight: 900; letter-spacing: -.01em; color: var(--forest); text-decoration: none; }
  .brand span { color: var(--gold); }
  .site-nav { display: flex; gap: 18px; font-size: 14px; font-weight: 600; color: var(--muted); }
  .site-nav a { text-decoration: none; }
  .site-nav a:hover { color: var(--forest); }
  main { padding: 28px 0 64px; }
  h1 { letter-spacing: -.02em; line-height: 1.25; }
  .badge {
    display: inline-flex; align-items: center; gap: 4px;
    background: var(--forest); color: #fff; font-size: 12px; font-weight: 700;
    padding: 3px 9px; border-radius: 999px; white-space: nowrap;
  }
  .badge.ghost { background: #eef0ec; color: var(--forest); }
  .badge.cat-art { background: #8a5a7a; }
  .badge.cat-study { background: #2f5d8a; }
  .badge.cat-lang { background: #1f7a6c; }
  .badge.cat-math { background: #2c5140; }
  .badge.cat-job { background: #8a6430; }
  .badge.cat-it { background: #3f4f9a; }
  .badge.cat-etc { background: #6c726e; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 16px; box-shadow: var(--shadow); }
  .ad-slot { background: #f3efe6; border: 1px dashed var(--gold); border-radius: 10px; padding: 20px; text-align: center; color: #7a6c5d; margin: 20px 0; font-size: 13px; }
  .site-footer { border-top: 1px solid var(--border); padding: 26px 0 40px; font-size: 13px; color: var(--muted); }
  .footer-inner { display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
  .site-footer a { color: var(--muted); text-decoration: none; margin-left: 14px; }
  .site-footer a:hover { color: var(--forest); }
  .note { font-size: 12.5px; color: var(--muted); line-height: 1.6; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  @media (max-width: 640px) {
    .header-inner { height: 54px; }
    .brand { font-size: 16px; }
    .site-nav { gap: 12px; font-size: 13px; }
  }
"""

INDEX_CSS = """
  .hero { padding: 26px 0 8px; }
  .eyebrow { display: inline-block; font-size: 12.5px; font-weight: 800; letter-spacing: .04em; color: var(--gold); margin-bottom: 8px; }
  .hero h1 { font-size: clamp(28px, 4.4vw, 42px); margin: 0 0 10px; }
  .hero p.lead { color: var(--muted); font-size: 16px; margin: 0 0 22px; max-width: 720px; }
  .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 20px 0 22px; }
  .stat { padding: 16px 18px; }
  .stat .num { font-size: 24px; font-weight: 900; color: var(--forest); letter-spacing: -.02em; }
  .stat .lbl { font-size: 12.5px; color: var(--muted); }
  .search-box { position: relative; margin: 6px 0 8px; }
  .search-box input {
    width: 100%; padding: 16px 18px 16px 46px; font-size: 16px; border: 1.5px solid #d3ccbd;
    border-radius: 14px; background: #fff; outline: none; box-shadow: var(--shadow);
  }
  .search-box input:focus { border-color: var(--forest); }
  .search-box::before {
    content: "⌕"; position: absolute; left: 16px; top: 50%; transform: translateY(-54%);
    font-size: 22px; color: var(--soft);
  }
  .search-feedback { font-size: 13px; color: var(--muted); min-height: 20px; padding-left: 4px; }
  .section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin: 34px 0 12px; flex-wrap: wrap; }
  .section-head h2 { font-size: 20px; margin: 0; letter-spacing: -.01em; }
  .section-head .sub { font-size: 13px; color: var(--muted); }
  .featured { display: flex; flex-wrap: wrap; gap: 8px; }
  .featured a {
    display: inline-flex; align-items: center; gap: 6px; padding: 9px 14px; border-radius: 999px;
    background: #fff; border: 1px solid var(--border); font-size: 14px; font-weight: 700; text-decoration: none;
  }
  .featured a:hover { border-color: var(--forest); color: var(--forest); }
  .featured a span { font-weight: 500; color: var(--muted); font-size: 12.5px; }
  .sido-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
  .sido-card { padding: 14px 16px; text-decoration: none; display: block; }
  .sido-card:hover { border-color: var(--forest); }
  .sido-card .top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
  .sido-card .nm { font-weight: 800; font-size: 15px; color: var(--forest); }
  .sido-card .cnt { font-size: 13px; font-weight: 700; white-space: nowrap; }
  .sido-card .bar { height: 5px; border-radius: 99px; background: #ece7dc; margin: 9px 0 7px; overflow: hidden; }
  .sido-card .bar i { display: block; height: 100%; background: linear-gradient(90deg, var(--forest), var(--forest-2)); border-radius: 99px; }
  .sido-card .meta { font-size: 12px; color: var(--muted); }
  .sido-block { margin: 18px 0 26px; }
  .sido-block h3 { font-size: 17px; margin: 0 0 10px; display: flex; align-items: baseline; gap: 8px; }
  .sido-block h3 span { font-size: 12.5px; font-weight: 600; color: var(--muted); }
  .region-grid { display: flex; flex-wrap: wrap; gap: 8px; }
  .region-chip {
    display: inline-flex; align-items: baseline; gap: 6px; padding: 8px 13px; border-radius: 10px;
    background: #fff; border: 1px solid var(--border); text-decoration: none; font-size: 13.5px; font-weight: 700;
  }
  .region-chip:hover { border-color: var(--forest); background: var(--forest); color: #fff; }
  .region-chip:hover small { color: #e6ede8; }
  .region-chip small { font-size: 12px; font-weight: 500; color: var(--muted); }
  .region-chip.hide { display: none; }
  .sido-block.hide { display: none; }
  .empty-msg { padding: 26px; text-align: center; color: var(--muted); display: none; }
  .source-box { padding: 20px 22px; margin-top: 36px; }
  .source-box h2 { font-size: 16px; margin: 0 0 8px; }
  .source-box ul { margin: 0; padding-left: 18px; }
  .source-box li { font-size: 13px; color: var(--muted); margin: 3px 0; }
  @media (max-width: 760px) {
    .stats { grid-template-columns: repeat(2, 1fr); }
    .stat .num { font-size: 20px; }
  }
"""

REGION_CSS = """
  .crumbs { font-size: 13px; color: var(--muted); margin: 4px 0 16px; }
  .crumbs a { text-decoration: none; }
  .crumbs a:hover { color: var(--forest); }
  .region-head h1 { font-size: clamp(24px, 3.6vw, 34px); margin: 0 0 4px; }
  .region-head .summary { color: var(--muted); margin: 0 0 16px; font-size: 14.5px; }
  .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 14px 0 22px; }
  .kpi { padding: 13px 15px; border-radius: 14px; background: #fff; border: 1px solid var(--border); }
  .kpi .num { font-size: 19px; font-weight: 900; color: var(--forest); letter-spacing: -.02em; }
  .kpi .lbl { font-size: 12px; color: var(--muted); }
  .controls { padding: 16px; margin: 0 0 14px; }
  .controls .search-row { display: flex; gap: 10px; flex-wrap: wrap; }
  .controls input[type=search] {
    flex: 1 1 260px; padding: 12px 14px; font-size: 15px; border: 1.5px solid #d3ccbd; border-radius: 10px;
    background: #fff; outline: none;
  }
  .controls input[type=search]:focus { border-color: var(--forest); }
  .controls select {
    padding: 12px 12px; font-size: 14px; border: 1.5px solid #d3ccbd; border-radius: 10px; background: #fff; color: var(--ink);
  }
  .toggle { display: inline-flex; align-items: center; gap: 6px; font-size: 13.5px; color: var(--muted); padding: 0 4px; cursor: pointer; }
  .toggle input { width: 16px; height: 16px; accent-color: var(--forest); }
  .cat-bar { display: flex; gap: 7px; flex-wrap: wrap; margin-top: 12px; }
  .fbtn {
    border: 1px solid var(--border); background: #fff; padding: 6px 12px; border-radius: 999px; cursor: pointer;
    font-size: 12.5px; font-weight: 700; color: var(--ink); font-family: inherit;
  }
  .fbtn:hover { border-color: var(--forest); }
  .fbtn.active { background: var(--forest); color: #fff; border-color: var(--forest); }
  .fbtn small { opacity: .7; font-weight: 500; margin-left: 3px; }
  .result-bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin: 10px 4px 10px; font-size: 13.5px; color: var(--muted); flex-wrap: wrap; }
  .result-bar strong { color: var(--forest); font-size: 14.5px; }
  .list { display: grid; grid-template-columns: minmax(0, 1fr); gap: 9px; }
  .ac-card {
    display: block; width: 100%; min-width: 0; text-align: left; font: inherit; color: inherit; cursor: pointer;
    background: #fff; border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; box-shadow: 0 1px 1px rgba(27,33,29,.03);
    transition: border-color .12s, box-shadow .12s, transform .12s;
  }
  .ac-card:hover { border-color: var(--forest); box-shadow: var(--shadow); }
  .ac-card:focus-visible { outline: 3px solid rgba(31,58,46,.25); outline-offset: 2px; }
  .ac-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 6px; }
  .ac-price { margin-left: auto; font-weight: 800; color: var(--forest); font-size: 14px; white-space: nowrap; }
  .ac-price.unknown { color: var(--soft); font-weight: 600; font-size: 12.5px; }
  .ac-name { font-size: 16.5px; font-weight: 800; letter-spacing: -.01em; line-height: 1.35; }
  .ac-meta { font-size: 13px; color: var(--muted); margin-top: 3px; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; }
  .ac-addr { font-size: 12.5px; color: var(--soft); margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .more-btn {
    display: block; width: 100%; margin: 14px 0 0; padding: 14px; font-size: 14px; font-weight: 800; font-family: inherit;
    color: var(--forest); background: #fff; border: 1.5px dashed #b9c4bb; border-radius: 12px; cursor: pointer;
  }
  .more-btn:hover { background: #f3f6f3; }
  .empty { padding: 34px 16px; text-align: center; color: var(--muted); display: none; }
  .empty strong { display: block; color: var(--ink); margin-bottom: 4px; }
  .loading { padding: 30px 16px; text-align: center; color: var(--muted); }
  .related { margin-top: 40px; padding: 20px; }
  .related h2 { font-size: 16px; margin: 0 0 10px; }
  .related .region-grid { display: flex; flex-wrap: wrap; gap: 8px; }
  .related a { padding: 7px 12px; border-radius: 9px; background: #fff; border: 1px solid var(--border); text-decoration: none; font-size: 13px; font-weight: 700; }
  .related a:hover { border-color: var(--forest); }
  dialog.detail {
    border: none; border-radius: 18px; padding: 0; width: min(640px, calc(100vw - 24px)); max-height: min(88vh, 820px);
    box-shadow: 0 24px 80px rgba(15,25,20,.28); color: var(--ink); background: #fff;
  }
  dialog.detail::backdrop { background: rgba(18,26,22,.48); backdrop-filter: blur(2px); }
  .dlg-inner { padding: 22px 22px 18px; overflow-y: auto; max-height: min(88vh, 820px); }
  .dlg-close {
    position: sticky; top: 0; float: right; border: 1px solid var(--border); background: #fff; border-radius: 999px;
    width: 34px; height: 34px; font-size: 18px; line-height: 1; cursor: pointer; color: var(--muted); z-index: 2;
  }
  .dlg-close:hover { color: var(--ink); border-color: var(--forest); }
  .dlg-name { font-size: 21px; font-weight: 900; letter-spacing: -.02em; margin: 8px 40px 6px 0; line-height: 1.3; }
  .dlg-badges { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
  .dlg-price { font-size: 15px; font-weight: 800; color: var(--forest); margin: 2px 0 14px; }
  .dlg-section-t { font-size: 13px; font-weight: 800; color: var(--forest); margin: 16px 0 6px; letter-spacing: .01em; }
  table.tbl { width: 100%; border-collapse: collapse; font-size: 13.5px; }
  table.tbl th, table.tbl td { padding: 9px 8px; border-bottom: 1px solid #eeeae0; text-align: left; vertical-align: top; }
  table.tbl th { width: 34%; color: var(--muted); font-weight: 600; background: #fbfaf6; }
  table.fee td:last-child { text-align: right; font-weight: 800; color: var(--forest); white-space: nowrap; }
  table.fee th { background: transparent; width: auto; color: var(--muted); font-weight: 600; }
  .dlg-note { font-size: 12px; color: var(--muted); margin-top: 12px; line-height: 1.6; }
  .tel-btn { display: inline-block; margin-top: 12px; padding: 10px 16px; border-radius: 10px; background: var(--forest); color: #fff; text-decoration: none; font-weight: 700; font-size: 14px; }
  @media (max-width: 700px) {
    .kpis { grid-template-columns: repeat(2, 1fr); }
    .controls { padding: 12px; }
    .ac-name { font-size: 15.5px; }
    .dlg-inner { padding: 16px 14px 14px; }
    .dlg-name { font-size: 18px; }
  }
"""

REGION_JS = r"""
(function () {
  var CFG = window.__REGION__ || {};
  var I = { id: 0, name: 1, cat: 2, type: 3, course: 4, dong: 5, addr: 6, phone: 7, cap: 8, tmin: 9, tmax: 10, t: 11, tsrc: 12, status: 13, realm: 14 };
  var CAT_CLASS = { "예체능": "cat-art", "입시·보습": "cat-study", "외국어·국제화": "cat-lang", "영어·수학": "cat-math", "직업·자격": "cat-job", "코딩·컴퓨터": "cat-it", "기타": "cat-etc" };
  var ITEMS = [];
  var view = [];
  var shown = 0;
  var PAGE = 40;
  var state = { q: "", cat: "ALL", sort: "price_asc", feeOnly: false };
  var $ = function (sel) { return document.querySelector(sel); };
  var listEl = $("#list");
  var moreEl = $("#more");
  var emptyEl = $("#empty");
  var loadingEl = $("#loading");
  var countEl = $("#resultCount");
  var searchEl = $("#q");
  var sortEl = $("#sort");
  var feeEl = $("#feeOnly");

  function won(v) { return Number(v || 0).toLocaleString("ko-KR") + "원"; }
  function priceText(it) {
    var a = it[I.tmin], b = it[I.tmax];
    if (!a) return "";
    return a === b ? won(a) : won(a) + " ~ " + won(b);
  }
  function catClass(c) { return CAT_CLASS[c] || "cat-etc"; }

  function match(it) {
    if (state.cat !== "ALL" && it[I.cat] !== state.cat) return false;
    if (state.feeOnly && !it[I.tmin]) return false;
    if (!state.q) return true;
    var hay = (it[I.name] + " " + it[I.course] + " " + it[I.dong] + " " + it[I.addr] + " " + it[I.cat] + " " + it[I.realm]).toLowerCase();
    var kws = state.q.toLowerCase().split(/\s+/).filter(Boolean);
    for (var k = 0; k < kws.length; k++) { if (hay.indexOf(kws[k]) === -1) return false; }
    return true;
  }
  function sortList(arr) {
    var s = state.sort;
    return arr.sort(function (x, y) {
      if (s === "price_asc" || s === "price_desc") {
        var a = x[I.tmin] || 0, b = y[I.tmin] || 0;
        if (!a && !b) return x[I.name].localeCompare(y[I.name], "ko");
        if (!a) return 1;
        if (!b) return -1;
        return s === "price_asc" ? a - b : b - a;
      }
      if (s === "name") return x[I.name].localeCompare(y[I.name], "ko");
      if (s === "cap") return (y[I.cap] || 0) - (x[I.cap] || 0);
      return 0;
    });
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function cardFor(it) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "ac-card";
    b.setAttribute("data-id", it[I.id]);
    var top = el("div", "ac-top");
    top.appendChild(el("span", "badge " + catClass(it[I.cat]), it[I.cat]));
    top.appendChild(el("span", "badge ghost", it[I.type]));
    var p = el("span", "ac-price" + (it[I.tmin] ? "" : " unknown"), it[I.tmin] ? priceText(it) : "교습비 미공개");
    top.appendChild(p);
    b.appendChild(top);
    b.appendChild(el("div", "ac-name", it[I.name]));
    var metaBits = [];
    if (it[I.course]) metaBits.push(it[I.course]);
    if (it[I.dong]) metaBits.push(it[I.dong]);
    b.appendChild(el("div", "ac-meta", metaBits.join(" · ") || it[I.addr]));
    if (it[I.addr]) b.appendChild(el("div", "ac-addr", it[I.addr]));
    b.addEventListener("click", function () { openDetail(it); });
    return b;
  }

  function render(reset) {
    if (reset) { listEl.textContent = ""; shown = 0; }
    var frag = document.createDocumentFragment();
    var end = Math.min(shown + PAGE, view.length);
    for (var i = shown; i < end; i++) frag.appendChild(cardFor(view[i]));
    listEl.appendChild(frag);
    shown = end;
    if (shown < view.length) {
      moreEl.style.display = "block";
      moreEl.textContent = "더 보기 (" + (view.length - shown).toLocaleString("ko-KR") + "곳 남음)";
    } else {
      moreEl.style.display = "none";
    }
    emptyEl.style.display = view.length ? "none" : "block";
  }

  function apply(reset) {
    view = sortList(ITEMS.filter(match));
    if (reset !== false) render(true);
    countEl.textContent = view.length.toLocaleString("ko-KR");
  }

  function openDetail(it) {
    var dlg = $("#detail");
    $("#dName").textContent = it[I.name];
    var badges = $("#dBadges");
    badges.textContent = "";
    badges.appendChild(el("span", "badge " + catClass(it[I.cat]), it[I.cat]));
    badges.appendChild(el("span", "badge ghost", it[I.type]));
    if (it[I.realm]) badges.appendChild(el("span", "badge ghost", it[I.realm]));
    $("#dPrice").textContent = it[I.tmin] ? (priceText(it) + (it[I.tmax] && it[I.tmax] !== it[I.tmin] ? " (과정별)" : "")) : "교습비가 공개되지 않은 학원입니다";

    var fees = $("#dFees");
    fees.textContent = "";
    var tlist = it[I.t] || [];
    if (tlist.length) {
      fees.style.display = "table";
      $("#dFeeTitle").style.display = "block";
      var thead = document.createElement("thead");
      var hr = document.createElement("tr");
      hr.appendChild(el("th", "", "교습과정·반"));
      hr.appendChild(el("th", "", "등록 교습비"));
      thead.appendChild(hr);
      fees.appendChild(thead);
      var tb = document.createElement("tbody");
      tlist.forEach(function (p) {
        var tr = document.createElement("tr");
        tr.appendChild(el("td", "", p[0] || "과정"));
        tr.appendChild(el("td", "", won(p[1])));
        tb.appendChild(tr);
      });
      fees.appendChild(tb);
      $("#dFeeMore").style.display = (it[I.tmax] && tlist.length >= 15) ? "block" : "none";
    } else {
      fees.style.display = "none";
      $("#dFeeTitle").style.display = "none";
      $("#dFeeMore").style.display = "none";
    }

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
    var info = $("#dInfo");
    info.textContent = "";
    rows.forEach(function (r) {
      var tr = document.createElement("tr");
      tr.appendChild(el("th", "", r[0]));
      tr.appendChild(el("td", "", r[1]));
      info.appendChild(tr);
    });
    var tel = $("#dTel");
    if (it[I.phone]) {
      tel.style.display = "inline-block";
      tel.href = "tel:" + String(it[I.phone]).replace(/[^\d+]/g, "");
      tel.textContent = "전화 걸기 · " + it[I.phone];
    } else {
      tel.style.display = "none";
    }
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
    try { history.replaceState(null, "", "#" + encodeURIComponent(it[I.id])); } catch (e) {}
  }

  function closeDetail() {
    var dlg = $("#detail");
    if (dlg.open) dlg.close();
    try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {}
  }

  function wire() {
    searchEl.addEventListener("input", function () { state.q = searchEl.value.trim(); apply(); });
    sortEl.addEventListener("change", function () { state.sort = sortEl.value; apply(); });
    feeEl.addEventListener("change", function () { state.feeOnly = feeEl.checked; apply(); });
    document.querySelectorAll(".fbtn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        document.querySelectorAll(".fbtn").forEach(function (b) { b.classList.remove("active"); });
        btn.classList.add("active");
        state.cat = btn.getAttribute("data-cat");
        apply();
      });
    });
    moreEl.addEventListener("click", function () { render(false); });
    $("#dClose").addEventListener("click", closeDetail);
    var dlg = $("#detail");
    dlg.addEventListener("click", function (e) { if (e.target === dlg) closeDetail(); });
    dlg.addEventListener("close", function () {
      try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {}
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && dlg.open) closeDetail(); });
    window.addEventListener("hashchange", function () {
      var h = decodeURIComponent((location.hash || "").slice(1));
      if (!h) return;
      var hit = ITEMS.filter(function (x) { return String(x[I.id]) === h; })[0];
      if (hit) openDetail(hit);
    });
  }

  function init() {
    wire();
    var url = "/data/" + encodeURIComponent(CFG.slug) + ".json";
    fetch(url)
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (data) {
        ITEMS = data.items || [];
        loadingEl.style.display = "none";
        apply();
        var hash = decodeURIComponent((location.hash || "").slice(1));
        if (hash) {
          var hit = ITEMS.filter(function (x) { return String(x[I.id]) === hash; })[0];
          if (hit) openDetail(hit);
        }
      })
      .catch(function (err) {
        loadingEl.innerHTML = "";
        loadingEl.appendChild(el("strong", "", "학원 목록을 불러오지 못했습니다."));
        loadingEl.appendChild(el("div", "", "잠시 후 다시 시도해 주세요. (" + err.message + ")"));
      });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
"""

INDEX_JS = r"""
(function () {
  var q = document.getElementById("q");
  var fb = document.getElementById("searchFeedback");
  var blocks = Array.prototype.slice.call(document.querySelectorAll(".sido-block"));
  var chips = Array.prototype.slice.call(document.querySelectorAll(".region-chip"));
  var empty = document.getElementById("emptyMsg");
  function run() {
    var v = (q.value || "").trim().toLowerCase();
    var shown = 0;
    var kws = v.split(/\s+/).filter(Boolean);
    chips.forEach(function (c) {
      var hay = (c.getAttribute("data-name") || "").toLowerCase();
      var ok = kws.every(function (k) { return hay.indexOf(k) !== -1; });
      c.classList.toggle("hide", !ok);
      if (ok) shown++;
    });
    blocks.forEach(function (b) {
      var any = b.querySelector(".region-chip:not(.hide)");
      b.classList.toggle("hide", !any);
    });
    fb.textContent = v ? ("'" + q.value.trim() + "' 검색 결과: " + shown.toLocaleString("ko-KR") + "개 시·군·구") : "";
    empty.style.display = shown ? "none" : "block";
  }
  q.addEventListener("input", run);
})();
"""


def header_html() -> str:
    return (
        '<header class="site-header"><div class="wrap header-inner">'
        '<a class="brand" href="/">ACADEMY<span>ARCHIVE</span></a>'
        '<nav class="site-nav"><a href="/#regions">지역 찾기</a><a href="/about.html">데이터 안내</a></nav>'
        "</div></header>"
    )


def footer_html() -> str:
    return (
        '<footer class="site-footer"><div class="wrap footer-inner">'
        "<span>데이터: 교육부 나이스(NEIS) 학원·교습소 현황 · 한국교육학술정보원 · 시·도교육청 공공데이터</span>"
        f'<span><a href="/about.html">데이터 안내</a><a href="/privacy.html">개인정보처리방침</a><a href="mailto:{html.escape(CONTACT_EMAIL)}">{html.escape(CONTACT_EMAIL)}</a></span>'
        "</div></footer>"
    )


def page_shell(title: str, description: str, body: str, canonical: str, extra_css: str = "", json_ld: dict | None = None) -> str:
    ld = f'<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>' if json_ld else ""
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <link rel="canonical" href="{html.escape(canonical)}">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{html.escape(canonical)}">
  {adsense_head_tag()}
  {ld}
  <style>{COMMON_CSS}{extra_css}</style>
</head>
<body>
{header_html()}
{body}
{footer_html()}
</body>
</html>
"""


def main():
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    REGION_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 이전 산출물 정리 (구조 변경: academy/*.html 제거 등)
    old_academy = DIST_DIR / "academy"
    if old_academy.exists():
        for p in old_academy.glob("*.html"):
            p.unlink()
        try:
            old_academy.rmdir()
        except OSError:
            pass
    for d in (REGION_DIR, DATA_DIR):
        for p in d.glob("*.*"):
            p.unlink()

    items = load_data()
    regions: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for a in items:
        regions[(a["sido"], a["sigungu"])].append(a)

    def sido_key(sido: str):
        return (SIDO_ORDER.index(sido) if sido in SIDO_ORDER else 99, sido)

    # ---------------- 지역별 통계 ----------------
    region_stats = {}
    for (sido, sigungu), arr in regions.items():
        tmins = [a["tmin"] for a in arr if a.get("tmin")]
        cats = Counter(a["cat"] for a in arr).most_common()
        types = Counter(a["type"] for a in arr)
        region_stats[(sido, sigungu)] = {
            "slug": region_slug(sido, sigungu),
            "label": f"{sido} {sigungu}",
            "count": len(arr),
            "with_tuition": len(tmins),
            "median_tmin": int(statistics.median(tmins)) if tmins else 0,
            "min_tmin": min(tmins) if tmins else 0,
            "max_tmax": max(a["tmax"] for a in arr if a.get("tmax")) if tmins else 0,
            "cats": cats,
            "types": types,
        }

    sido_stats = []
    for sido in sorted({k[0] for k in regions}, key=sido_key):
        arr = [r for (s, _), r in region_stats.items() if s == sido]
        cnt = sum(r["count"] for r in arr)
        with_t = sum(r["with_tuition"] for r in arr)
        sido_stats.append({"sido": sido, "count": cnt, "with_tuition": with_t, "regions": len(arr)})
    total_count = len(items)
    total_with_tuition = sum(1 for a in items if a.get("tmin"))
    total_regions = len(regions)
    max_sido = max(s["count"] for s in sido_stats)
    today = datetime.now().strftime("%Y-%m-%d")

    # ---------------- 메인 페이지 ----------------
    stat_cards = (
        '<div class="stats">'
        f'<div class="stat card"><div class="num">{total_count:,}</div><div class="lbl">등록 학원·교습소 (곳)</div></div>'
        f'<div class="stat card"><div class="num">{total_with_tuition:,}</div><div class="lbl">교습비 공개 ({total_with_tuition / total_count * 100:.1f}%)</div></div>'
        f'<div class="stat card"><div class="num">{total_regions}</div><div class="lbl">전국 시·군·구</div></div>'
        f'<div class="stat card"><div class="num">{len(sido_stats)}</div><div class="lbl">시·도</div></div>'
        "</div>"
    )

    feat_html = []
    for sido, sigungu in FEATURED_REGIONS:
        st = region_stats.get((sido, sigungu))
        if not st:
            continue
        feat_html.append(
            f'<a href="/region/{st["slug"]}.html">{html.escape(sigungu)} <span>{html.escape(sido)} · {st["count"]:,}곳</span></a>'
        )
    featured = '<div class="featured">' + "".join(feat_html) + "</div>"

    sido_cards = []
    for st in sido_stats:
        pct = st["count"] / max_sido * 100
        sido_cards.append(
            f'<a class="sido-card card" href="#sido-{slugify(st["sido"])}">'
            f'<div class="top"><span class="nm">{html.escape(st["sido"])}</span><span class="cnt">{st["count"]:,}곳</span></div>'
            f'<div class="bar"><i style="width:{pct:.1f}%"></i></div>'
            f'<div class="meta">{st["regions"]}개 시군구 · 교습비 공개 {st["with_tuition"]:,}곳</div></a>'
        )
    sido_grid = '<div class="sido-grid">' + "".join(sido_cards) + "</div>"

    region_blocks = []
    for st in sido_stats:
        sido = st["sido"]
        sub = sorted(
            [(sg, region_stats[(sido, sg)]) for (s, sg) in regions if s == sido],
            key=lambda x: (-x[1]["count"], x[0]),
        )
        chips = []
        for sg, rst in sub:
            chips.append(
                f'<a class="region-chip" href="/region/{rst["slug"]}.html" data-name="{html.escape(sido + " " + sg)}">'
                f'{html.escape(sg)} <small>{rst["count"]:,}곳</small></a>'
            )
        region_blocks.append(
            f'<div class="sido-block" id="sido-{slugify(sido)}">'
            f'<h3>{html.escape(sido)} <span>{st["count"]:,}곳 · {st["regions"]}개 시군구</span></h3>'
            f'<div class="region-grid">{"".join(chips)}</div></div>'
        )

    index_body = f"""
<main>
  <div class="wrap">
    <section class="hero">
      <span class="eyebrow">전국 학원·교습소 교습비 아카이브</span>
      <h1>우리 동네 학원,<br>교습비 한눈에</h1>
      <p class="lead">교육청에 등록된 전국 {total_count:,}곳 학원·교습소의 교습비와 과정·주소·정원을 시·군·구별로 정리했습니다. 지역을 고르면 학원명·과목·동네로 바로 찾아볼 수 있습니다.</p>
      {stat_cards}
    </section>

    <section aria-label="지역 검색">
      <div class="search-box">
        <label class="sr-only" for="q">지역 검색</label>
        <input id="q" type="search" placeholder="시·도 또는 시·군·구 검색 (예: 목포, 강남구, 수원, 제주)" autocomplete="off">
      </div>
      <div class="search-feedback" id="searchFeedback" role="status"></div>
    </section>

    <div class="section-head"><h2>대표 지역 바로가기</h2><span class="sub">학원이 많은 주요 지역</span></div>
    {featured}

    <div class="section-head"><h2>시·도별 현황</h2><span class="sub">교육청 등록 기준 · 2026년 12월</span></div>
    {sido_grid}

    {ad_slot("Google AdSense 광고 영역 (메인)")}

    <div class="section-head" id="regions"><h2>전국 시·군·구 목록</h2><span class="sub">총 {total_regions}개 지역 · 많은 순</span></div>
    <div class="empty-msg" id="emptyMsg">검색어와 일치하는 지역이 없습니다.<br><small>시·군·구 이름(예: 목포, 강남)으로 다시 검색해 보세요.</small></div>
    {''.join(region_blocks)}

    <div class="card source-box">
      <h2>데이터 안내</h2>
      <ul>
        <li><strong>학원 현황·교습비:</strong> 교육부 나이스(NEIS) 학원·교습소 현황(2026년 12월 수집)과 각 시·도교육청 공개 파일데이터(2025~2026년 기준)</li>
        <li><strong>전국 시설 현황 보강·교차 확인:</strong> 한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」(2026-04-30 기준) — 전화번호·정원 등 누락 항목 보충</li>
        <li>교습비는 교육청에 등록·신고된 과정별 금액이며, 교재비·모의고사비 등은 별도일 수 있습니다. 실제 수강료는 학원에 직접 확인하세요.</li>
        <li>보다 자세한 기준과 출처는 <a href="/about.html">데이터 안내</a> 페이지에 정리했습니다.</li>
      </ul>
    </div>
  </div>
</main>
<script>{INDEX_JS}</script>
"""

    (DIST_DIR / "index.html").write_text(
        page_shell(
            "전국 학원·교습소 교습비 비교 | ACADEMY ARCHIVE",
            f"전국 {total_count:,}곳 학원·교습소의 교육청 등록 교습비와 과정·주소·정원을 시·군·구별로 비교하세요. 교습비 공개 {total_with_tuition:,}곳.",
            index_body,
            f"{SITE_URL}/",
            extra_css=INDEX_CSS,
            json_ld={
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": "ACADEMY ARCHIVE",
                "url": f"{SITE_URL}/",
                "inLanguage": "ko",
                "potentialAction": {
                    "@type": "SearchAction",
                    "target": f"{SITE_URL}/#regions",
                    "query-input": "required name=q",
                },
            },
        ),
        encoding="utf-8",
    )

    # ---------------- 지역 페이지 + 데이터 JSON ----------------
    for (sido, sigungu), arr in sorted(regions.items(), key=lambda kv: (sido_key(kv[0][0]), -len(kv[1]), kv[0][1])):
        st = region_stats[(sido, sigungu)]
        slug = st["slug"]
        cats = st["cats"]
        types = st["types"]

        def pack(a: dict) -> list:
            tsrc = a.get("tsrc", "")
            if tsrc == "NEIS":
                tsrc = "나이스(NEIS) 실시간"
            return [
                a["id"], a["name"], a["cat"], a["type"], a.get("course", ""), a.get("dong", ""),
                a.get("addr", ""), a.get("phone", ""), a.get("cap", 0), a.get("tmin", 0), a.get("tmax", 0),
                a.get("t", []), tsrc, a.get("status", ""), a.get("realm", ""),
            ]

        arr_sorted = sorted(arr, key=lambda a: (0 if a.get("tmin") else 1, a.get("tmin") or 0, a["name"]))
        payload = {
            "slug": slug,
            "label": st["label"],
            "sido": sido,
            "sigungu": sigungu,
            "count": st["count"],
            "withTuition": st["with_tuition"],
            "updated": today,
            "items": [pack(a) for a in arr_sorted],
        }
        (DATA_DIR / f"{slug}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        cat_btns = [f'<button type="button" class="fbtn active" data-cat="ALL">전체 <small>{st["count"]:,}</small></button>']
        for c, n in cats:
            cat_btns.append(f'<button type="button" class="fbtn" data-cat="{html.escape(c)}">{html.escape(c)} <small>{n:,}</small></button>')

        rate = st["with_tuition"] / st["count"] * 100 if st["count"] else 0
        kpis = (
            '<div class="kpis">'
            f'<div class="kpi"><div class="num">{st["count"]:,}</div><div class="lbl">등록 학원·교습소</div></div>'
            f'<div class="kpi"><div class="num">{st["with_tuition"]:,}</div><div class="lbl">교습비 공개 ({rate:.0f}%)</div></div>'
            f'<div class="kpi"><div class="num">{fmt_won(st["median_tmin"]) if st["median_tmin"] else "-"}</div><div class="lbl">교습비 중위값(최저 기준)</div></div>'
            f'<div class="kpi"><div class="num">{types.get("학원", 0):,} · {types.get("교습소", 0):,}</div><div class="lbl">학원 · 교습소</div></div>'
            "</div>"
        )

        # 같은 시·도 다른 지역 링크 (많은 순 상위 10곳)
        siblings = sorted(
            [((s, sg), region_stats[(s, sg)]) for (s, sg) in regions if s == sido and sg != sigungu],
            key=lambda x: (-x[1]["count"], x[0][1]),
        )[:12]
        related = ""
        if siblings:
            rel = "".join(
                f'<a href="/region/{rst["slug"]}.html">{html.escape(sg)} <small>{rst["count"]:,}곳</small></a>'
                for (_, sg), rst in siblings
            )
            related = (
                f'<section class="related card"><h2>{html.escape(sido)} 다른 지역 학원 보기</h2>'
                f'<div class="region-grid">{rel}</div></section>'
            )

        summary_text = (
            f"{html.escape(sido)} {html.escape(sigungu)}에는 교육청에 등록된 학원·교습소가 {st['count']:,}곳 있고, "
            f"이 중 {st['with_tuition']:,}곳의 교습비가 공개되어 있습니다. "
            + (
                f"교습비(최저 기준) 중위값은 {fmt_won(st['median_tmin'])}이며, "
                f"과정별 교습비 범위는 {fmt_won(st['min_tmin'])}부터 {fmt_won(st['max_tmax'])}까지입니다. "
                if st["median_tmin"] else ""
            )
            + "학원명·과목·동네로 검색하거나 분류·교습비 순으로 정렬해 보세요."
        )
        h1 = f"{sigungu} 학원·교습소 교습비 비교"
        title = f"{h1} ({st['count']:,}곳) | ACADEMY ARCHIVE"
        desc = (
            f"{sido} {sigungu} 학원·교습소 {st['count']:,}곳의 교육청 등록 교습비·교습과정·주소를 검색하고 비교하세요."
        )

        region_body = f"""
<main>
  <div class="wrap">
    <nav class="crumbs" aria-label="위치"><a href="/">홈</a> › <a href="/#sido-{slugify(sido)}">{html.escape(sido)}</a> › <span>{html.escape(sigungu)}</span></nav>
    <header class="region-head">
      <h1>{html.escape(h1)}</h1>
      <p class="summary">{summary_text}</p>
    </header>
    {kpis}
    {ad_slot("Google AdSense 광고 영역 (상단)")}
    <section class="controls card" aria-label="검색과 정렬">
      <div class="search-row">
        <label class="sr-only" for="q">학원명·과목·동네 검색</label>
        <input id="q" type="search" placeholder="학원명·과목·동네 검색 (예: 수학, 영어, 대치동)" autocomplete="off">
        <label class="sr-only" for="sort">정렬</label>
        <select id="sort">
          <option value="price_asc">교습비 낮은순</option>
          <option value="price_desc">교습비 높은순</option>
          <option value="name">이름순</option>
          <option value="cap">정원 많은순</option>
        </select>
        <label class="toggle"><input type="checkbox" id="feeOnly"> 교습비 공개만</label>
      </div>
      <div class="cat-bar" role="group" aria-label="분류 필터">{''.join(cat_btns)}</div>
    </section>
    <div class="result-bar"><span>검색 결과 <strong id="resultCount">{st['count']:,}</strong>곳</span><span class="note">교습비는 교육청 등록 기준 · 과정·기간에 따라 다를 수 있음</span></div>
    <div id="loading" class="loading">학원 목록을 불러오는 중…</div>
    <div class="list" id="list"></div>
    <div class="empty" id="empty"><strong>조건에 맞는 학원이 없습니다.</strong>검색어나 필터를 바꿔 보세요.</div>
    <button type="button" class="more-btn" id="more" style="display:none"></button>
    {ad_slot("Google AdSense 광고 영역 (하단)")}
    {related}
    <p class="note" style="margin-top:22px;">* 본 페이지의 교습비는 교육청에 등록·신고된 과정별 금액입니다. 교재비·모의고사비·차량비 등은 별도일 수 있고, 실제 반별 수강료는 학원에 직접 확인해 주세요. 폐원·개명 등으로 실제와 다른 정보가 있을 수 있습니다.</p>
  </div>
</main>
<dialog class="detail" id="detail" aria-labelledby="dName">
  <div class="dlg-inner">
    <button type="button" class="dlg-close" id="dClose" aria-label="닫기">✕</button>
    <div class="dlg-badges" id="dBadges"></div>
    <h2 class="dlg-name" id="dName"></h2>
    <div class="dlg-price" id="dPrice"></div>
    <div class="dlg-section-t" id="dFeeTitle">과정별 등록 교습비</div>
    <table class="tbl fee" id="dFees"></table>
    <div class="note" id="dFeeMore" style="display:none;margin-top:6px;">* 교습비가 낮은 순으로 최대 15개 과정만 표시합니다.</div>
    <div class="dlg-section-t">기본 정보</div>
    <table class="tbl" id="dInfo"></table>
    <a class="tel-btn" id="dTel" href="#">전화 걸기</a>
    <p class="dlg-note">* 교육청 등록 기준입니다. 교재비·모의고사비 등 기타 경비와 실제 반별 수강료는 학원에 직접 확인해 주세요.</p>
  </div>
</dialog>
<script>window.__REGION__ = {{"slug": {json.dumps(slug)}, "label": {json.dumps(st['label'], ensure_ascii=False)}}};</script>
<script>{REGION_JS}</script>
"""

        (REGION_DIR / f"{slug}.html").write_text(
            page_shell(
                title,
                desc,
                region_body,
                f"{SITE_URL}/region/{slug}.html",
                extra_css=REGION_CSS,
                json_ld={
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE_URL}/"},
                        {"@type": "ListItem", "position": 2, "name": sido, "item": f"{SITE_URL}/#sido-{slugify(sido)}"},
                        {"@type": "ListItem", "position": 3, "name": sigungu, "item": f"{SITE_URL}/region/{slug}.html"},
                    ],
                },
            ),
            encoding="utf-8",
        )

    # ---------------- 정적 페이지 ----------------
    def static_page(title: str, body_html: str, desc: str) -> str:
        body = f"""
<main><div class="wrap">
  <nav class="crumbs"><a href="/">홈</a> › <span>{html.escape(title)}</span></nav>
  <article class="card" style="padding:26px 26px;">
    <h1 style="margin:0 0 14px;font-size:26px;">{html.escape(title)}</h1>
    {body_html}
  </article>
</div></main>"""
        return page_shell(f"{title} | ACADEMY ARCHIVE", desc, body, f"{SITE_URL}/{ '' }")

    about_body = f"""
<p><strong>ACADEMY ARCHIVE</strong>는 전국 학원·교습소의 교육청 등록 현황과 교습비를 시·군·구별로 찾아볼 수 있게 정리한 공개 정보 아카이브입니다.</p>
<h2 style="font-size:18px;margin:22px 0 8px;">수록 현황</h2>
<ul>
  <li>총 등록 학원·교습소: <strong>{total_count:,}곳</strong> (학원 {sum(1 for a in items if a['type']=='학원'):,}곳 · 교습소 {sum(1 for a in items if a['type']=='교습소'):,}곳)</li>
  <li>교습비 공개: <strong>{total_with_tuition:,}곳</strong> ({total_with_tuition / total_count * 100:.1f}%)</li>
  <li>지역: 전국 <strong>{total_regions}개 시·군·구</strong> · {len(sido_stats)}개 시·도</li>
  <li>기준일: {today} 수집 · 데이터 ⓒ 공공데이터포털 및 각 시·도교육청</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">데이터 출처</h2>
<ul>
  <li><strong>교육부 나이스(NEIS) 학원·교습소 현황</strong> — 17개 시·도교육청의 학원·교습소 지정 현황과 교습비 공개 내용(과정별 교습비, 정원, 주소, 전화번호)</li>
  <li><strong>한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」</strong> (공공데이터포털, 2026-04-30 기준) — 전국 시설 현황 보강(전화번호·정원·교습과정) 및 교차 확인</li>
  <li><strong>시·도교육청 파일데이터</strong>(공공데이터포털 및 교육청 자료실) — 서울특별시교육청, 부산광역시교육청, 대구광역시교육청, 인천광역시교육청(동부), 대전광역시교육청, 울산광역시교육청, 경기도교육청, 강원특별자치도교육청, 충청북도교육청, 충청남도교육청, 전북특별자치도교육청, 전남광주통합특별시교육청, 경상북도교육청, 경상남도교육청, 제주특별자치도교육청</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">교습비 읽는 법</h2>
<ul>
  <li>교습비는 교육청에 등록·신고된 <strong>과정별 금액</strong>입니다. 과정마다 기간·주당 횟수·대상이 달라 금액이 다릅니다.</li>
  <li>목록의 금액은 해당 학원에서 공개한 교습비의 <strong>최저~최고 범위</strong>이며, 카드를 누르면 과정별 금액을 볼 수 있습니다.</li>
  <li>교재비·모의고사비·재료비·급식비·차량비 등은 포함되지 않을 수 있으므로 실제 수강료는 학원에 직접 확인하세요.</li>
  <li>일부 교육청 자료는 <strong>총교습비</strong>(과정 전체 기간 기준)만 공개되어 월 환산 금액과 다를 수 있습니다.</li>
</ul>
<h2 style="font-size:18px;margin:22px 0 8px;">유의사항</h2>
<ul>
  <li>본 사이트는 공개된 자료를 정리한 것으로, 학원의 폐원·개명·이전·교습비 변경이 반영되지 않았을 수 있습니다.</li>
  <li>정보의 정확성을 보장하지 않으며, 수강 계약 전 학원과 교육청에 최신 정보를 확인하시기 바랍니다.</li>
  <li>문의: <a href="mailto:{html.escape(CONTACT_EMAIL)}">{html.escape(CONTACT_EMAIL)}</a></li>
</ul>
"""
    privacy_body = f"""
<p>ACADEMY ARCHIVE는 회원가입이나 로그인 없이 이용할 수 있으며, 이용자가 직접 입력한 개인정보를 수집하지 않습니다.</p>
<ul>
  <li>검색어 등 입력 내용은 이용자 브라우저 안에서만 처리되며 서버에 저장되지 않습니다.</li>
  <li>본 사이트는 Google AdSense 광고를 게재할 수 있으며, 이 과정에서 Google 등 광고 사업자가 쿠키를 사용할 수 있습니다.</li>
  <li>브라우저 설정에서 쿠키 저장을 거부하거나 삭제할 수 있습니다.</li>
  <li>문의: <a href="mailto:{html.escape(CONTACT_EMAIL)}">{html.escape(CONTACT_EMAIL)}</a></li>
</ul>
"""
    (DIST_DIR / "about.html").write_text(static_page("데이터 안내", about_body, "ACADEMY ARCHIVE 데이터 출처와 교습비 기준 안내"), encoding="utf-8")
    (DIST_DIR / "privacy.html").write_text(static_page("개인정보처리방침", privacy_body, "ACADEMY ARCHIVE 개인정보처리방침"), encoding="utf-8")
    (DIST_DIR / "404.html").write_text(
        page_shell(
            "페이지를 찾을 수 없습니다 (404) | ACADEMY ARCHIVE",
            "요청하신 페이지를 찾을 수 없습니다.",
            '<main><div class="wrap"><article class="card" style="padding:26px;"><h1 style="margin-top:0;font-size:24px;">페이지를 찾을 수 없습니다</h1><p>주소를 다시 확인하거나 <a href="/">전국 지역 목록</a>에서 찾아보세요.</p></article></div></main>',
            f"{SITE_URL}/404.html",
        ),
        encoding="utf-8",
    )

    if ADSENSE_CLIENT:
        pub_id = ADSENSE_CLIENT.replace("ca-", "")
        (DIST_DIR / "ads.txt").write_text(f"google.com, {pub_id}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")

    # ---------------- sitemap / robots ----------------
    urls = [f"{SITE_URL}/", f"{SITE_URL}/about.html", f"{SITE_URL}/privacy.html"]
    for (sido, sigungu) in sorted(regions, key=lambda k: (sido_key(k[0]), k[1])):
        urls.append(f"{SITE_URL}/region/{region_slug(sido, sigungu)}.html")
    entries = "\n".join(f"  <url><loc>{html.escape(u)}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    (DIST_DIR / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}\n</urlset>\n',
        encoding="utf-8",
    )
    (DIST_DIR / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")

    # ---------------- 결과 요약 ----------------
    dist_files = [p for p in DIST_DIR.rglob("*") if p.is_file()]
    dist_size = sum(p.stat().st_size for p in dist_files)
    print(f"빌드 완료: 지역 {len(regions)}개 + 학원 {len(items):,}곳 → dist 파일 {len(dist_files)}개 ({dist_size / 1e6:.1f}MB)")
    print(f"  index.html / region/*.html {len(list(REGION_DIR.glob('*.html')))}개 / data/*.json {len(list(DATA_DIR.glob('*.json')))}개")
    biggest = sorted(dist_files, key=lambda p: p.stat().st_size, reverse=True)[:5]
    print("  큰 파일:", ", ".join(f"{p.relative_to(DIST_DIR)} {p.stat().st_size / 1e6:.2f}MB" for p in biggest))


if __name__ == "__main__":
    main()
