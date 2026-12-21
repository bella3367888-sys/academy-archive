#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""검증: 우리동네좋은학원 Phase 3 — 모눈 공책 학군 매거진 + 교습비 비교 피드 (1440 · 390).

사용: python3 scripts/verify_notebook.py            (로컬 dist → http://127.0.0.1:8765 자동 기동)
      python3 scripts/verify_notebook.py https://academy.jeonnampost.kr live

검증 항목: 콘솔 오류 0 · HTTP 4xx/5xx 0 · 가로 넘침 0 · 노출 <select> 0 ·
  스쿨 블루 #1D4ED8 / 노트 옐로우 #F59E0B / 스쿨존 코랄 #FB7185 / 배경 #FFFDF7 + 24px 모눈 ·
  제목 Gowun Dodum(font-display:swap, preconnect) · 본문 Pretendard · 가격 tabular-nums ·
  열린 책/학사모 SVG 로고(<text> 0) · 히어로 북일러스트 SVG(<text> 0, 로드) ·
  대상 연령 탭 4종(홈·지역) · 지역/동별 탭 + 과목별 평균 대비 막대 피드(SSR + 탭 전환 동작) ·
  포스트잇 탭 카드(radius 12px · box-shadow 0 3px 0 #E5E7EB · 과목 idx-tab) ·
  돌봄·도서관·스쿨존 안전 브리핑 스트립(실데이터 수치) ·
  교습비 월 총액 ↔ 시간당 단가 원클릭 토글(카드·상세 모달·localStorage 유지) ·
  모바일 sticky 연령대 칩(--hdrtop) · 하단 스티키 전환 바(학원·돌봄·학교·유치원·도서관·안전) ·
  터치 타겟 44px+ · ★ 찜 · 검색 · 우리동네+ 드롭다운(390 잘림 0).
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
TAG = sys.argv[2] if len(sys.argv) > 2 else "local"
OUT = ROOT / "screenshots" / f"notebook-v7-{TAG}"
OUT.mkdir(parents=True, exist_ok=True)
EXE = Path("/workspace/.pw/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell")
LIBS = "/workspace/.libs/usr/lib/x86_64-linux-gnu:/workspace/.sysroot/usr/lib/x86_64-linux-gnu"
MOKPO = {"latitude": 34.8091, "longitude": 126.4285}

report = {"pass": [], "fail": [], "errors": [], "http": [], "metrics": {}, "shots": []}


def check(name, ok, detail=None):
    (report["pass"] if ok else report["fail"]).append(name if detail is None else f"{name} :: {detail}")
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))


def launch_kwargs():
    env = dict(os.environ)
    cur = env.get("LD_LIBRARY_PATH", "")
    if EXE.exists():
        env["LD_LIBRARY_PATH"] = LIBS + (":" + cur if cur else "")
        return {"executable_path": str(EXE), "env": env}
    return {"env": env}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_local():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 8765), functools.partial(Quiet, directory=str(DIST)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def wire(page, label):
    page.on("console", lambda m: report["errors"].append(f"{label}-console {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: report["errors"].append(f"{label}-pageerror {e}"))
    page.on("response", lambda r: report["http"].append(f"{r.status} {r.url}") if r.status >= 400 else None)


def no_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")


def visible_selects(page):
    return page.evaluate("""() => [...document.querySelectorAll('select')].filter(s => {
      const r = s.getBoundingClientRect(), cs = getComputedStyle(s);
      return r.width > 2 && r.height > 2 && cs.visibility !== 'hidden' && cs.display !== 'none' && cs.opacity !== '0';
    }).length""")


def shot(page, name, full=False):
    p = OUT / f"{TAG}-{name}.png"
    page.screenshot(path=str(p), full_page=full)
    report["shots"].append(str(p))


def main():
    base = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].startswith("http") else "http://127.0.0.1:8765"
    httpd = None
    if base.startswith("http://127.0.0.1"):
        httpd = start_local()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, **launch_kwargs())

        # ================= 데스크톱 1440 =================
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                                  geolocation=MOKPO, permissions=["geolocation"])
        page = ctx.new_page()
        wire(page, "d")
        page.goto(base + "/", wait_until="networkidle")
        page.wait_for_timeout(800)
        shot(page, "home-desktop")
        shot(page, "home-desktop-full", full=True)

        # 배경·토큰
        bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        bgi = page.evaluate("() => getComputedStyle(document.body).backgroundImage")
        bgs = page.evaluate("() => getComputedStyle(document.body).backgroundSize")
        check("배경 #FFFDF7", bg == "rgb(255, 253, 247)", bg)
        check("24px 모눈 패턴 배경", "24px 24px" in bgs and "linear-gradient" in bgi, f"{bgs} · {bgi[:50]}")
        tok = page.evaluate("""() => { const cs = getComputedStyle(document.documentElement);
          return [cs.getPropertyValue('--blue').trim(), cs.getPropertyValue('--yellow').trim(), cs.getPropertyValue('--coral').trim()]; }""")
        check("테마 토큰 스쿨블루·노트옐로우·코랄", tok == ["#1D4ED8", "#F59E0B", "#FB7185"], tok)

        # 폰트
        h1f = page.evaluate("() => getComputedStyle(document.querySelector('h1')).fontFamily")
        bf = page.evaluate("() => getComputedStyle(document.body).fontFamily")
        check("제목 Gowun Dodum", "Gowun Dodum" in h1f, h1f[:60])
        check("본문 Pretendard", "Pretendard" in bf, bf[:60])
        fonts_css = page.evaluate("() => [...document.styleSheets].map(s => s.href || '').join(' ')")
        check("Gowun Dodum CDN font-display=swap + preconnect",
              "fonts.googleapis.com/css2" in fonts_css and "display=swap" in fonts_css
              and page.locator('link[rel="preconnect"][href="https://fonts.gstatic.com"]').count() == 1, fonts_css[:90])
        loaded_fonts = page.evaluate("() => document.fonts ? [...document.fonts].filter(f => /Gowun Dodum/i.test(f.family)).length : 0")
        check("Gowun Dodum 폰트 로드", loaded_fonts >= 1, f"{loaded_fonts} face")

        # 로고·히어로
        logo = page.evaluate("""() => { const s = document.querySelector('header.top svg.logo-svg'); if (!s) return null;
          return { text: s.querySelectorAll('text').length, w: Math.round(s.getBoundingClientRect().width), paths: s.querySelectorAll('path').length }; }""")
        check("헤더 로고 열린 책+학사모 SVG (<text> 0)", bool(logo) and logo["text"] == 0 and logo["paths"] >= 5 and logo["w"] >= 28, logo)
        hero = page.evaluate("""() => { const i = document.querySelector('.nb-hero-art img'); if (!i) return null;
          const r = i.getBoundingClientRect(); return { src: i.getAttribute('src'), w: Math.round(r.width), h: Math.round(r.height), nw: i.naturalWidth, nh: i.naturalHeight }; }""")
        check("히어로 북일러스트 SVG 로드 + aspect(640/440)", bool(hero) and "hero-notebook.svg" in hero["src"] and hero["nw"] > 0
              and hero["w"] > 200 and abs(hero["h"] - hero["w"] * 440 / 640) <= 3, hero)
        hero_raw = ""
        try:
            hero_raw = (DIST / "brand" / "hero-notebook.svg").read_text(encoding="utf-8") if (DIST / "brand" / "hero-notebook.svg").exists() else ""
        except Exception:
            hero_raw = ""
        if hero_raw:
            check("히어로 SVG <text> 0 · 한글 없음", "<text" not in hero_raw and not any("\uac00" <= c <= "\ud7a3" for c in hero_raw), f"{len(hero_raw)}자")

        # 헤더·6탭
        check("경쾌한 헤더 상단 3색 룰", page.evaluate("() => getComputedStyle(document.querySelector('header.top'), '::before').height") == "5px")
        ptabs = page.locator(".ptabs .ptab")
        check("상단 6개 캠퍼스 메뉴 유지", ptabs.count() == 6 and all(k in page.locator(".ptabs").inner_text() for k in ["학교·급식", "학원·교습비", "돌봄", "안전", "도서관", "유치원"]), ptabs.count())
        check("홈 노출 <select> 0", visible_selects(page) == 0, visible_selects(page))
        check("데스크톱 가로 넘침 없음(홈)", no_overflow(page))

        # 대상 연령 탭
        age_tabs = page.locator(".feed-age-tabs .age-tab")
        age_txt = " ".join(age_tabs.nth(i).inner_text() for i in range(age_tabs.count()))
        check("대상 연령 탭 4종(영유아·유치원|초등|중·고등|예체능·어학)",
              age_tabs.count() == 4 and all(k in age_txt for k in ["영유아·유치원", "초등", "중·고등", "예체능·어학"]), age_txt)
        check("연령 탭 기본 전체(미선택) + 탭별 컬러", all(age_tabs.nth(i).get_attribute("aria-pressed") == "false" for i in range(4))
              and page.evaluate("() => getComputedStyle(document.querySelector('.age-tab[data-age=elem]')).borderBottomColor") == "rgb(29, 78, 216)")

        # 피드
        page.locator("#tuitionFeed").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        page.locator("#tuitionFeed").screenshot(path=str(OUT / f"{TAG}-home-feed.png"))
        rt = page.locator(".rtabs .rtab")
        dt = page.locator(".dtabs .dtab")
        sb = page.locator("#feedBars .sb-row")
        meta0 = page.locator("#feedMeta").inner_text()
        check("지역 탭 33개(전남·광주 27 + 대표 6) · 첫 탭 목포시", rt.count() == 33 and rt.nth(0).inner_text() == "목포시" and "on" in (rt.nth(0).get_attribute("class") or ""), rt.count())
        check("동별 탭(전체 + 상위 동네 8) · 옥암동 포함", dt.count() == 9 and "옥암동" in page.locator(".dtabs").inner_text(), dt.count())
        check("과목별 막대 7과목(SSR) · 목포시 504곳", sb.count() == 7 and "504" in meta0 and "140,000원" in meta0, meta0.replace("\n", " "))
        barw = page.evaluate("() => [...document.querySelectorAll('#feedBars .sb-track i')].map(e => Math.round(e.getBoundingClientRect().width))")
        check("막대 그래프 폭 0 초과 · 평균 세로선 존재", all(w > 10 for w in barw) and page.locator("#feedBars .sb-track em").count() == 7, barw)
        idx_txt = " ".join(sb.nth(i).locator(".idx-tab").inner_text() for i in range(7))
        check("과목 인덱스 라벨(수학·영어·국어·과학·예체능·코딩·외국어)", all(k in idx_txt for k in ["수학", "영어", "국어", "과학", "예체능", "코딩", "외국어"]), idx_txt)
        idx_col = page.evaluate("""() => { const g = k => getComputedStyle(document.querySelector('#feedBars .idx-' + k)).backgroundColor;
          return [g('math'), g('eng'), g('art')]; }""")
        check("인덱스 컬러 수학=파랑·영어=주황·예체능=민트", idx_col == ["rgb(29, 78, 216)", "rgb(245, 158, 11)", "rgb(16, 185, 129)"], idx_col)
        check("전국 평균 대비 문구", "전국 평균" in page.locator("#feedBars").inner_text() and "대비" in page.locator("#feedBars").inner_text())

        # 연령 탭 동작
        page.locator(".feed-age-tabs .age-tab[data-age='elem']").click()
        page.wait_for_timeout(600)
        meta1 = page.locator("#feedMeta").inner_text()
        check("연령 탭 '초등' 클릭 → 피드 갱신(초등 표시)", "초등" in meta1 and page.locator(".feed-age-tabs .age-tab[data-age='elem']").get_attribute("aria-pressed") == "true", meta1.replace("\n", " ")[:80])
        page.locator(".feed-age-tabs .age-tab[data-age='elem']").click()
        page.wait_for_timeout(400)
        check("연령 탭 재클릭 → 전체 복귀", page.locator(".feed-age-tabs .age-tab[data-age='elem']").get_attribute("aria-pressed") == "false")

        # 지역·동 탭 동작
        rt.nth(10).click()
        page.wait_for_timeout(600)
        meta_r = page.locator("#feedMeta").inner_text()
        rname = rt.nth(10).inner_text()
        check(f"지역 탭 '{rname}' 클릭 → 피드·동네 탭 갱신", rname in meta_r and page.locator(".rtabs .rtab.on").inner_text() == rname, meta_r.replace("\n", " ")[:70])
        dts = page.locator(".dtabs .dtab")
        d0 = dts.nth(1).get_attribute("data-dong")
        dts.nth(1).click()
        page.wait_for_timeout(450)
        meta_d = page.locator("#feedMeta").inner_text()
        check(f"동별 탭 '{d0}' 클릭 → 피드 갱신", d0 in meta_d and page.locator(".dtabs .dtab.on").inner_text().startswith(d0), meta_d.replace("\n", " ")[:70])
        page.locator(".rtabs .rtab").nth(0).click()
        page.wait_for_timeout(500)
        check("지역 탭 '목포시' 복귀", "목포시" in page.locator("#feedMeta").inner_text())

        # 안전 브리핑 스트립
        page.locator(".safety-strip").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        page.locator(".safety-strip").screenshot(path=str(OUT / f"{TAG}-home-strip.png"))
        mc = page.locator(".safety-strip .mcard")
        mc_txt = page.locator(".safety-strip").inner_text().replace("\n", " ")
        check("돌봄·도서관·스쿨존 안전 브리핑 매거진 스트립 3장",
              mc.count() == 3 and all(k in mc_txt for k in ["돌봄·아동센터", "도서관·열람실", "어린이보호구역", "스쿨존"]), mc.count())
        check("스트립 실데이터(9,628 · 3,627 · 14,162 · CCTV 11,369/31,171)",
              all(k in mc_txt for k in ["9,628", "3,627", "14,162", "11,369", "31,171"]))
        hrefs = [mc.nth(i).get_attribute("href") for i in range(3)]
        check("스트립 링크 /care/ /library/ /safety/", hrefs == ["/care/", "/library/", "/safety/"], hrefs)
        mnav_vis = page.locator(".mnav").is_visible()
        check("데스크톱에서 모바일 하단 바 숨김", not mnav_vis)

        # 우리동네+ 드롭다운(데스크톱)
        xl = page.locator(".xl-btn").first
        xl.click()
        page.wait_for_timeout(300)
        xl_info = page.evaluate("""() => { const p = document.querySelector('.xl-panel'); if (!p) return null;
          const r = p.getBoundingClientRect(); const as = [...p.querySelectorAll('a')]; return { vis: r.width > 0 && r.height > 0, l: r.left, r: r.right, vw: innerWidth, links: as.length, hub: as.some(a => a.getAttribute('href') === 'https://hub.jeonnampost.kr'), txt: p.innerText.replace(/\\s+/g, ' ').slice(0, 80) }; }""")
        check("우리동네+ 드롭다운 열림(15개 포털+허브)", bool(xl_info) and xl_info["vis"] and xl_info["links"] >= 16 and xl_info["hub"], xl_info and {k: xl_info[k] for k in ("links", "hub")})
        check("데스크톱 드롭다운 뷰포트 안", bool(xl_info) and xl_info["l"] >= 0 and xl_info["r"] <= xl_info["vw"] + 1)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # 검색
        page.locator("#q").click()
        page.fill("#q", "목포 수학")
        page.wait_for_timeout(700)
        dd_links = page.locator("#qd a").count()
        check("통합 검색 '목포 수학' 드롭다운 결과", page.locator("#qd").is_visible() and dd_links > 0, dd_links)
        page.keyboard.press("Escape")

        # ================= 데스크톱: 목포시 지역 페이지 =================
        page.goto(base + "/region/전라남도-목포시.html", wait_until="networkidle")
        page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=25000)
        page.wait_for_timeout(500)
        shot(page, "region-desktop")
        check("지역 페이지 h1 목포시 학원", "목포시" in page.locator("h1").inner_text(), page.locator("h1").inner_text()[:40])

        # 페이지 연령 탭
        pat = page.locator(".page-age-tabs .age-tab")
        check("지역 페이지 연령대 탭 4종", pat.count() == 4)
        cnt0 = page.locator("#resultCount").inner_text().replace(",", "")
        pat.nth(2).click()  # 중·고등
        page.wait_for_timeout(500)
        cnt1 = page.locator("#resultCount").inner_text().replace(",", "")
        check("연령대 탭 '중·고등' 필터 동작", 0 < int(cnt1) < int(cnt0) and pat.nth(2).get_attribute("aria-pressed") == "true", f"{cnt0} → {cnt1}")
        pat.nth(2).click()
        page.wait_for_timeout(400)
        check("연령대 탭 해제 → 전체 복귀", page.locator("#resultCount").inner_text().replace(",", "") == cnt0)

        # 과목별 평균 대비 교습비 차트
        sc = page.locator(".subjchart")
        check("과목별 평균 대비 교습비 막대(전국 평균 세로선)", sc.count() == 1 and sc.locator(".sb-row").count() >= 5 and sc.locator(".sb-track em").count() >= 5 and "전국 평균" in sc.inner_text(), sc.locator(".sb-row").count() if sc.count() else 0)
        page.locator(".subjchart").scroll_into_view_if_needed()
        page.wait_for_timeout(350)
        page.screenshot(path=str(OUT / f"{TAG}-region-chart.png"))
        check("기존 분야별 시세 차트 유지(6분류)", page.locator(".chartcard .chart-row").count() == 6)
        check("지역 페이지 노출 <select> 0", visible_selects(page) == 0, visible_selects(page))
        check("데스크톱 가로 넘침 없음(지역)", no_overflow(page))

        # 카드 스타일 + 인덱스 탭
        page.locator("#list .ac-card").first.scroll_into_view_if_needed()
        page.wait_for_timeout(350)
        card_info = page.evaluate("""() => { const c = document.querySelector('#list .ac-card'); const cs = getComputedStyle(c);
          const t = c.querySelector(':scope > .idx-tab'); const i = document.querySelector("#list .ac-card .idx-tab");
          return { radius: cs.borderTopLeftRadius, shadow: cs.boxShadow, tabs: document.querySelectorAll('#list .ac-card > .idx-tab').length,
                   cards: document.querySelectorAll('#list .ac-card').length, first: t ? t.textContent : '', bg: i ? getComputedStyle(i).backgroundColor : '' }; }""")
        check("포스트잇 탭 카드 radius 12px", card_info["radius"] == "12px", card_info["radius"])
        check("카드 하단 입체 보더 box-shadow 0 3px 0 #E5E7EB", "rgb(229, 231, 235) 0px 3px 0px" in card_info["shadow"], card_info["shadow"][:60])
        check("카드마다 과목 인덱스 라벨", card_info["tabs"] == card_info["cards"] and card_info["cards"] >= 40, f"{card_info['tabs']}/{card_info['cards']} · 첫 {card_info['first']}")
        page.screenshot(path=str(OUT / f"{TAG}-region-cards.png"))

        # 교습비 토글: 월 총액 ↔ 시간당 단가
        pm = page.locator(".price-mode button")
        check("교습비 원클릭 토글(월 총액/시간당 단가)", pm.count() == 2 and pm.nth(0).inner_text() == "월 총액" and pm.nth(1).inner_text() == "시간당 단가")
        # 시간 정보가 있는(독서실이 아닌) 카드 찾기
        target_idx = page.evaluate("""() => { const cs = [...document.querySelectorAll('#list .ac-card')];
          for (let i = 0; i < cs.length; i++) { const t = cs[i].querySelector(':scope > .idx-tab'); if (t && !/독서실/.test(t.textContent)) return i; } return -1; }""")
        check("시간당 단가 대상 카드 존재(독서실 제외)", target_idx >= 0, target_idx)
        if target_idx >= 0:
            before = page.locator("#list .ac-card").nth(target_idx).locator(".ac-price").inner_text()
            pm.nth(1).click()
            page.wait_for_timeout(500)
            after = page.locator("#list .ac-card").nth(target_idx).locator(".ac-price").inner_text()
            stored = page.evaluate("() => localStorage.getItem('aa_price_mode')")
            check("'시간당 단가' 토글 → 카드 가격이 시간당으로 전환", "시간당" in after and before != after and "월" in after, f"{before.replace(chr(10),' / ')} → {after.replace(chr(10),' / ')}")
            check("토글 선택 localStorage 저장", stored == "hour", stored)
            page.reload(wait_until="networkidle")
            page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0", timeout=25000)
            page.wait_for_timeout(400)
            persisted = page.evaluate("() => { const b = document.querySelector('.price-mode button[data-pm=hour]'); return b ? b.getAttribute('aria-pressed') : null; }")
            check("새로고침 후에도 시간당 단가 유지", persisted == "true", persisted)
            pm2 = page.locator(".price-mode button")
            pm2.nth(0).click()
            page.wait_for_timeout(400)
            back = page.locator("#list .ac-card").nth(target_idx).locator(".ac-price").inner_text()
            check("'월 총액' 토글 → 월 교습비 표시 복귀", "시간당" not in back and "원" in back, back.replace("\n", " / "))
            page.evaluate("() => localStorage.removeItem('aa_price_mode')")

        # 상세 모달 (시간당 환산 열)
        page.locator("#list .ac-card .ac-main").nth(max(target_idx, 0)).click()
        page.wait_for_timeout(600)
        dlg = page.evaluate("""() => { const d = document.getElementById('detail'); const h = document.getElementById('dHourly');
          return { open: d.open, hourlyHidden: h.hidden, hourly: h.textContent, cols: [...document.querySelectorAll('#dFees thead th')].map(x => x.textContent),
                   hrCell: (document.querySelector('#dFees .fee-hr') || {}).textContent || '' }; }""")
        check("상세 모달 열림 + 시간당 환산 안내", dlg["open"] and dlg["hourlyHidden"] is False and "시간당" in dlg["hourly"], dlg["hourly"][:60])
        check("과정별 교습비 표 '시간당(환산)' 열", "시간당(환산)" in " ".join(dlg["cols"]) and dlg["hrCell"].startswith("약"), dlg["cols"])
        page.screenshot(path=str(OUT / f"{TAG}-region-dialog.png"))
        # ★ 찜
        page.locator("#dFav").click()
        page.wait_for_timeout(400)
        fav_n = page.evaluate("() => { const b = document.querySelector('[data-fav-count]'); const raw = localStorage.getItem('aa_fav_v2') || '{}'; return { badge: b && !b.hidden ? b.textContent : '', n: Object.keys(JSON.parse(raw)).length }; }")
        check("★ 찜 동작(상세 모달 → 저장·배지)", fav_n["n"] >= 1 and fav_n["badge"] not in ("", "0"), fav_n)
        page.locator("#dClose").click()
        page.wait_for_timeout(300)
        page.evaluate("() => localStorage.removeItem('aa_fav_v2')")

        # 검색 필터
        page.fill("#q", "수학")
        page.wait_for_timeout(500)
        rc_q = page.locator("#resultCount").inner_text().replace(",", "")
        check("지역 페이지 검색 '수학' 필터", 0 < int(rc_q) < 504, rc_q)
        page.fill("#q", "")

        # 하단 다른 탭 페이지도 노트북 테마 (돌봄 허브)
        page.goto(base + "/care/", wait_until="networkidle")
        page.wait_for_timeout(700)
        check("/care/ 탭 허브 노트북 테마 적용", page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(255, 253, 247)" and page.locator(".hero").count() == 1)
        check("/care/ 가로 넘침 없음", no_overflow(page))
        ctx.close()

        # ================= 모바일 390 =================
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                                  geolocation=MOKPO, permissions=["geolocation"], is_mobile=True, has_touch=True)
        mp = ctx.new_page()
        wire(mp, "m")
        mp.goto(base + "/", wait_until="networkidle")
        mp.wait_for_timeout(900)
        shot(mp, "home-mobile")
        shot(mp, "home-mobile-full", full=True)
        check("모바일 홈 가로 넘침 0px", no_overflow(mp), mp.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"))
        check("모바일 홈 노출 <select> 0", visible_selects(mp) == 0)

        # 모바일 연령대 칩(유·초·중·고) 고정
        age_info = mp.evaluate("""() => { const e = document.querySelector('.feed-age-tabs'); const cs = getComputedStyle(e);
          const btns = [...e.querySelectorAll('.age-tab')]; return { pos: cs.position, top: cs.top, hdr: getComputedStyle(document.documentElement).getPropertyValue('--hdrtop').trim(),
            shorts: btns.map(b => b.querySelector('.ag-short').textContent), longs: btns.map(b => getComputedStyle(b.querySelector('.ag-long')).display),
            hs: btns.map(b => Math.round(b.getBoundingClientRect().height)), ws: btns.map(b => Math.round(b.getBoundingClientRect().width)) }; }""")
        check("모바일 상단 고정 연령대 칩(유·초·중·고) 4개", age_info["pos"] == "sticky" and age_info["shorts"] == ["유", "초", "중·고", "예·어"] and all(x == "none" for x in age_info["longs"]), age_info["shorts"])
        check("모바일 연령대 칩 44×44px+", all(h >= 44 for h in age_info["hs"]) and all(w >= 44 for w in age_info["ws"]), list(zip(age_info["ws"], age_info["hs"])))
        check("sticky 헤더 높이(--hdrtop) 동기화", age_info["hdr"].endswith("px") and age_info["hdr"] != "0px", age_info["hdr"])
        mp.evaluate("document.querySelector('.feed-age-tabs').scrollIntoView({block:'start', behavior:'instant'}); window.scrollBy({top: 260, behavior:'instant'});")
        mp.wait_for_timeout(700)
        sticky_box = mp.evaluate("""() => { const e = document.querySelector('.feed-age-tabs'); const r = e.getBoundingClientRect();
          const h = document.querySelector('header.top').getBoundingClientRect(); return { top: Math.round(r.top), bottom: Math.round(r.bottom), hdrH: Math.round(h.height), hdrTop: Math.round(h.top) }; }""")
        check("스크롤 시 연령대 칩이 헤더 바로 아래 고정", abs(sticky_box["top"] - sticky_box["hdrH"]) <= 2 and sticky_box["hdrTop"] == 0, sticky_box)
        mp.screenshot(path=str(OUT / f"{TAG}-home-mobile-sticky.png"))

        # 모바일 피드 동작
        mp.locator(".feed-age-tabs .age-tab[data-age='infant']").scroll_into_view_if_needed()
        mp.locator(".feed-age-tabs .age-tab[data-age='infant']").click()
        mp.wait_for_timeout(700)
        check("모바일 연령 칩 '유' 탭 전환", "영유아·유치원" in mp.locator("#feedMeta").inner_text())
        mp.locator(".feed-age-tabs .age-tab[data-age='infant']").click()
        mp.wait_for_timeout(400)
        check("모바일 피드 과목별 막대 표시", mp.locator("#feedBars .sb-row").count() >= 5)
        sb_cols = mp.evaluate("""() => { const r = document.querySelector('#feedBars .sb-row').getBoundingClientRect(); const c = document.querySelector('#itemText, #feedBars .sb-row');
          return Math.round(r.width); }""")
        check("모바일 피드 행 폭이 뷰포트 안", 0 < sb_cols <= 390, sb_cols)

        # 모바일 하단 스티키 전환 바
        mn = mp.locator(".mnav")
        mn_box = mn.evaluate("e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e); return { fixed: cs.position, bottom: Math.round(innerHeight - r.bottom), labels: [...e.querySelectorAll('a')].map(a => a.innerText.replace(/\\s+/g, ' ').trim()), hs: [...e.querySelectorAll('a')].map(a => Math.round(a.getBoundingClientRect().height)) }; }")
        check("모바일 하단 스티키 전환 바(학원·돌봄·학교·유치원·도서관·안전)", mn_box["fixed"] == "fixed" and abs(mn_box["bottom"]) <= 1 and len(mn_box["labels"]) == 6 and all(k in " ".join(mn_box["labels"]) for k in ["학원", "돌봄", "도서관", "안전"]), mn_box["labels"])
        check("하단 바 터치 타겟 44px+", all(h >= 44 for h in mn_box["hs"]), mn_box["hs"])

        # 모바일 우리동네+ 드롭다운 잘림 0
        xl = mp.locator(".xl-btn").first
        xl.click()
        mp.wait_for_timeout(400)
        xl_m = mp.evaluate("""() => { const p = document.querySelector('.xl-panel'); if (!p) return null; const r = p.getBoundingClientRect();
          return { l: Math.round(r.left), r: Math.round(r.right), w: Math.round(r.width), vw: innerWidth, h: Math.round(r.height), vis: r.width > 0 && r.height > 0 }; }""")
        check("모바일 우리동네+ 드롭다운 뷰포트 안(잘림 0)", bool(xl_m) and xl_m["vis"] and xl_m["l"] >= 0 and xl_m["r"] <= xl_m["vw"], xl_m)
        mp.screenshot(path=str(OUT / f"{TAG}-home-mobile-xlink.png"))
        mp.locator(".xl-btn").first.click()
        mp.wait_for_timeout(250)

        # 모바일 안전 스트립
        mp.locator(".safety-strip").scroll_into_view_if_needed()
        mp.wait_for_timeout(400)
        mp.locator(".safety-strip").screenshot(path=str(OUT / f"{TAG}-home-mobile-strip.png"))
        check("모바일 스트립 3장 세로 스택", mp.locator(".safety-strip .mcard").count() == 3 and no_overflow(mp))

        # 모바일 지역 페이지
        mp.goto(base + "/region/전라남도-목포시.html", wait_until="networkidle")
        mp.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0", timeout=25000)
        mp.wait_for_timeout(600)
        shot(mp, "region-mobile")
        shot(mp, "region-mobile-full", full=True)
        check("모바일 지역 페이지 가로 넘침 0px", no_overflow(mp), mp.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"))
        check("모바일 지역 페이지 노출 <select> 0", visible_selects(mp) == 0)
        # 연령대 칩: 페이지 연령 탭 sticky (스크롤 후 --hdrtop 위치)
        mp.evaluate("document.querySelector('.page-age-tabs').scrollIntoView({block:'start', behavior:'instant'}); window.scrollBy({top: 420, behavior:'instant'});")
        mp.wait_for_timeout(700)
        st2 = mp.evaluate("""() => { const e = document.querySelector('.page-age-tabs'); const r = e.getBoundingClientRect(); const h = document.querySelector('header.top').getBoundingClientRect();
          return { top: Math.round(r.top), hdrH: Math.round(h.height), hdrTop: Math.round(h.top), pos: getComputedStyle(e).position }; }""")
        check("지역 페이지 스크롤 시 연령대 칩 헤더 아래 고정", st2["pos"] == "sticky" and abs(st2["top"] - st2["hdrH"]) <= 2, st2)
        mp.screenshot(path=str(OUT / f"{TAG}-region-mobile-sticky.png"))

        # 모바일 칩 터치 타겟
        tg = mp.evaluate("""() => { const q = s => [...document.querySelectorAll(s)].map(e => Math.round(e.getBoundingClientRect().height));
          return { schip: q('.schip'), fbtn: q('.fbtn'), dchip: q('.dchip'), price: q('.price-mode button') }; }""")
        check("모바일 필터·토글 터치 타겟 44px+", all(h >= 44 for h in tg["schip"] + tg["fbtn"] + tg["dchip"] + tg["price"]), tg)

        # 모바일 시간당 토글
        mp.locator(".price-mode button[data-pm='hour']").scroll_into_view_if_needed()
        mp.locator(".price-mode button[data-pm='hour']").click()
        mp.wait_for_timeout(500)
        t_idx = mp.evaluate("""() => { const cs = [...document.querySelectorAll('#list .ac-card')];
          for (let i = 0; i < cs.length; i++) { const t = cs[i].querySelector(':scope > .idx-tab'); if (t && !/독서실/.test(t.textContent)) return i; } return -1; }""")
        t_price = mp.locator("#list .ac-card").nth(max(t_idx, 0)).locator(".ac-price").inner_text() if t_idx >= 0 else ""
        check("모바일 원클릭 시간당 단가 전환", "시간당" in t_price, t_price.replace("\n", " / "))
        mp.locator("#list .ac-card").nth(max(t_idx, 0)).scroll_into_view_if_needed()
        mp.wait_for_timeout(300)
        mp.screenshot(path=str(OUT / f"{TAG}-region-mobile-hourly.png"))
        mp.evaluate("() => localStorage.removeItem('aa_price_mode')")

        # 모바일 카드·차트 잘림 없음
        card_w = mp.evaluate("() => { const c = document.querySelector('#list .ac-card'); const r = c.getBoundingClientRect(); return Math.round(r.width); }")
        check("모바일 카드가 뷰포트 폭 안", 0 < card_w <= 390, card_w)
        mp.locator(".subjchart").scroll_into_view_if_needed()
        mp.wait_for_timeout(300)
        mp.locator(".subjchart").screenshot(path=str(OUT / f"{TAG}-region-mobile-subjchart.png"))
        ctx.close()
        browser.close()

    if httpd:
        httpd.shutdown()

    report["summary"] = {"pass": len(report["pass"]), "fail": len(report["fail"]), "errors": len(report["errors"]), "http": len(report["http"])}
    (OUT / "report-notebook.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n== SUMMARY ==", report["summary"])
    if report["errors"]:
        print("ERRORS:", report["errors"][:8])
    if report["http"]:
        print("HTTP:", report["http"][:8])
    sys.exit(1 if (report["fail"] or report["errors"] or report["http"]) else 0)


if __name__ == "__main__":
    main()
