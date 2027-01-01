#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2027-01-01 검수: academy '시군+과목' 페이지 확대 — /subject/<과목>/ · /subject/<과목>/<시군>/ + sitemap 추가.
데이터: dist/data/<시도>-<시군>.json items[2](분류: 과목) · items[4](세부 과목) · items[9,10](수강료 최저·최고).
"""
import html, json, re, urllib.parse
from pathlib import Path
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
SITE = "https://academy.jeonnampost.kr"
E = lambda s: html.escape(str(s or ""), quote=True)
fmt = lambda n: f"{round(n):,}"

CATS = {
    "입시·보습": "ipsi-boseup",
    "영어·수학": "english-math",
    "외국어·국제화": "foreign-language",
    "예체능": "arts-sports",
    "직업·자격": "job-cert",
    "코딩·컴퓨터": "coding-computer",
}
CSS = ('<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'
       '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&display=swap">'
       '<link rel="stylesheet" href="/css/site.css?v=42bb814803">'
       '<link rel="stylesheet" href="/css/academy_override.css?v=20270101">'
       '<link rel="stylesheet" href="/css/academy_patch.css?v=20270101">'
       '<link rel="stylesheet" href="/css/hub_ecosystem_polish.css?v=20270101">'
       '<link rel="stylesheet" href="/css/academy_polish.css?v=20270101">')


def head(title, desc, path):
    url = SITE + path
    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{E(title)}</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{url}">'
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="우리동네좋은학원">'
            f'<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{url}">'
            f'<link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="manifest" href="/manifest.webmanifest">' + CSS + '</head>')


TOP = ('<body><a class="skip" href="#main">본문 바로가기</a><header class="top"><div class="top-in">'
       '<a class="brand" href="/">우리동네좋은학원</a></div></header><main id="main">')
FOOT = ('</main><footer><p><a href="/">학원 찾기</a> · <a href="/subject/">과목별</a> · <a href="/region/">시군구별</a> · '
        '<a href="/privacy">개인정보처리방침</a></p>'
        '<p>자료: 교육부·시도교육청 학원·교습소 교습비 등 공개 자료(지역별 2026-12-31 갱신)</p>'
        '<script src="/js/app.js" defer></script></body></html>')


def main():
    files = [p for p in DIST.joinpath("data").glob("*.json") if "-" in p.name]
    regions = {}
    for p in files:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(d, dict) and "items" in d and "slug" in d:
            regions[d["slug"]] = d
    cat_reg = defaultdict(lambda: defaultdict(list))
    cat_tot = Counter()
    for slug, d in regions.items():
        for it in d["items"]:
            cat = it[2]
            if cat in CATS:
                cat_reg[cat][slug].append(it)
                cat_tot[cat] += 1
    total = sum(cat_tot.values())

    # ---- /subject/ 전체
    rows = []
    for cat, cslug in CATS.items():
        rows.append(f'<tr><td><a href="/subject/{cslug}/">{E(cat)}</a></td><td>{fmt(cat_tot[cat])}</td><td>{len(cat_reg[cat])}</td></tr>')
    body = ('<h1>과목별 학원·교습소</h1>'
            f'<p>전국 학원·교습소 {fmt(total)}곳을 과목(교육청 분류)과 시군으로 나눠 정리했습니다. '
            '과목을 고르면 시군별로, 시군을 고르면 그 지역 학원의 세부 과목·수강료를 봅니다.</p>'
            '<table><thead><tr><th>과목</th><th>학원·교습소</th><th>시군 수</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table>'
            '<p><a href="/region/">← 시군구별로 보기</a></p>')
    p = DIST / "subject" / "index.html"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(head("과목별 학원·교습소 찾기 — 입시·보습·영어·수학·예체능·코딩 | 우리동네좋은학원",
                      f"전국 학원·교습소 {fmt(total)}곳을 과목별·시군별로 찾아보세요.", "/subject/") + TOP + body + FOOT, encoding="utf-8")

    nregion = 0
    for cat, cslug in CATS.items():
        byreg = cat_reg[cat]
        # ---- /subject/<과목>/
        rows = []
        for rslug, its in sorted(byreg.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            label = regions[rslug].get("label") or regions[rslug].get("label", rslug)
            rows.append(f'<tr><td><a href="/subject/{cslug}/{urllib.parse.quote(rslug)}/">{E(label)}</a></td><td>{fmt(len(its))}</td>'
                        f'<td>{fmt(sum(1 for x in its if x[9] or x[10]))}</td></tr>')
        body = (f'<h1>{E(cat)} 학원·교습소 — 시군별</h1>'
                f'<p>전국 {E(cat)} 학원·교습소 <b>{fmt(cat_tot[cat])}곳</b>을 시군별로 정리했습니다. 시군을 누르면 학원 이름·세부 과목·수강료를 봅니다.</p>'
                f'<p><a href="/subject/">← 과목 전체</a></p>'
                '<table><thead><tr><th>시군</th><th>학원·교습소</th><th>수강료 공개</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table>')
        p = DIST / "subject" / cslug / "index.html"; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(head(f"{cat} 학원·교습소 — 시군별 목록 | 우리동네좋은학원",
                          f"전국 {cat} 학원·교습소 {fmt(cat_tot[cat])}곳을 시군별로 정리했습니다.", f"/subject/{cslug}/") + TOP + body + FOOT, encoding="utf-8")

        # ---- /subject/<과목>/<시군>/
        for rslug, its in byreg.items():
            reg = regions[rslug]
            label = reg.get("label") or rslug
            its = sorted(its, key=lambda x: (x[1] or ""))
            li_rows = []
            for it in its:
                low, high = it[9], it[10]
                if low and high and even(high != low):
                    price = f"{fmt(low)}~{fmt(high)}원"
                elif low or high:
                    price = f"{fmt(low or high)}원"
                else:
                    price = "수강료 미공개"
                li_rows.append(f'<li><b>{E(it[1])}</b> <span class="mut">{E(it[3])} · {E(it[4] or it[2])} · {E(it[5])}</span>'
                               f'<div class="mut">{E(it[6])}{(" · " + E(it[7])) if it[7] not in (None, "", "null") else ""}</div><div>수강료: {price}</div></li>')
            body = (f'<h1>{E(label)} {E(cat)} 학원·교습소 {fmt(len(its))}곳</h1>'
                    f'<p>{E(label)}에서 {E(cat)}을 가르치는 학원·교습소 <b>{fmt(len(its))}곳</b>입니다. 세부 과목과 수강료(교육청 공개 기준)를 함께 봅니다.</p>'
                    f'<p><a href="/subject/{cslug}/">← {E(cat)} 시군 전체</a> · <a href="/region/{urllib.parse.quote(rslug)}">← {E(label)} 전체 학원</a></p>'
                    '<ul class="vlist">' + "".join(li_rows) + '</ul>')
            p = DIST / "subject" / cslug / rslug / "index.html"; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(head(f"{label} {cat} 학원·교습소 {fmt(len(its))}곳 | 우리동네좋은학원",
                              f"{label} {cat} 학원·교습소 {fmt(len(its))}곳의 세부 과목·수강료·주소.", f"/subject/{cslug}/{urllib.parse.quote(rslug)}/") + TOP + body + FOOT, encoding="utf-8")
            nregion += 1

    # ---- sitemap
    sm = (DIST / "sitemap.xml").read_text(encoding="utf-8")
    add = [f"{SITE}/subject/"] + [f"{SITE}/subject/{c}/" for c in CATS.values()] + \
          [f"{SITE}/subject/{c}/{urllib.parse.quote(r)}/" for c, byreg in ((CATS[k], v) for k, v in cat_reg.items()) for r in byreg]
    ins = "".join(f'  <url><loc>{E(u)}</loc></url>\n' for u in add if u not in sm)
    sm = sm.replace("</urlset>", ins + "</urlset>")
    (DIST / "sitemap.xml").write_text(sm, encoding="utf-8")
    print("subject cats", len(CATS), "region-pages", nregion, "sitemap", sm.count("<loc>"))


def even(x):
    return x


if __name__ == "__main__":
    main()
