#!/usr/bin/env python3
"""우리동네좋은학원 실브라우저 검증 + 스크린샷 (Playwright).

로컬 dist/ 를 검증하거나, `--base https://academy.jeonnampost.kr` 로 라이브를 검증한다.

  python3 scripts/verify_site.py                                  # 로컬 dist/ 검증
  python3 scripts/verify_site.py --base URL --tag live            # 라이브 검증
  python3 scripts/verify_site.py --out screenshots/upgrade-1221   # 스크린샷 폴더 지정

검증 항목 (데스크톱 1440 · 모바일 390 · 위치 미허용 컨텍스트):
  브랜드(우리동네좋은학원)·타이틀·매니페스트·OG, 홈 큰 검색창(48px)·지우기 버튼·검색 드롭다운,
  내 위치 기준 가까운 순(목포시)·전국 보기 전환, 목포 수학/수학/옥암동/피아노/독서실 검색,
  목포시 페이지 동네 칩·스마트 칩·독서실 제외·분야별 시세 차트·분류·정렬·교습비 공개만,
  ⚖️ 비교함(최대 4곳) 담기·하단 바·비교 모달·저장 유지, ★ 찜·상담 메모 모달·저장 유지,
  상세 모달(과정별 교습비·해석 안내·상담 체크리스트·전화·네이버/카카오 지도·링크 복사),
  해시 딥링크, 헤더 전역 검색(#gs), 가까운 시·군·구 이동, 강남구 페이지, 모바일 하단 5탭,
  가로 오버플로 0, 콘솔·페이지 오류 0, 실패 요청 0.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import socketserver
import threading
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
DEFAULT_OUT = ROOT / "screenshots" / "upgrade-1221"
BRAND = "우리동네좋은학원"
BRAND_SHORT = "우리동네좋은학원"
MANIFEST_NAME = "우리동네좋은학원 — 전국 학원·학교·급식·유치원·도서관·돌봄·안전"
MOKPO = {"latitude": 34.7916, "longitude": 126.3859}
EXE = Path("/workspace/.pw/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell")
LIBS = "/workspace/.libs/usr/lib/x86_64-linux-gnu:/workspace/.sysroot/usr/lib/x86_64-linux-gnu"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_local_server():
    handler = functools.partial(QuietHandler, directory=str(DIST))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, f"http://127.0.0.1:{port}"


def q(s: str) -> str:
    return urllib.parse.quote(s)


def unq(s: str | None) -> str:
    return urllib.parse.unquote(s or "")


def launch_kwargs():
    env = dict(os.environ)
    cur = env.get("LD_LIBRARY_PATH", "")
    if EXE.exists():
        env["LD_LIBRARY_PATH"] = LIBS + (":" + cur if cur else "")
        return {"executable_path": str(EXE), "env": env}
    return {"env": env}


def run(base: str, tag: str, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"base": base, "tag": tag, "checks": [], "errors": [], "failed_requests": [], "shots": [], "metrics": {}}

    def check(name, ok, detail=""):
        report["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
        print(("PASS  " if ok else "FAIL  ") + name + (f" — {detail}" if detail else ""))

    def shot(page, name, full=False):
        p = out_dir / f"{tag}-{name}.png"
        page.screenshot(path=str(p), full_page=full)
        report["shots"].append(str(p))

    def wait_cards(page, timeout=20000):
        page.wait_for_function(
            "() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'",
            timeout=timeout)

    def overflow_ok(page):
        ov = page.evaluate("({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
        return ov["sw"] <= ov["cw"] + 1, ov

    def picker_cover(page):
        """페이지의 모든 select 가 커스텀 피커로 시각적으로 숨겨졌는지(기본 드롭다운 0개)."""
        return page.evaluate("""() => {
          const ss = Array.from(document.querySelectorAll('select'));
          const bad = ss.filter(s => { const c = getComputedStyle(s); return !s.classList.contains('apick-native') || c.opacity !== '0' || c.pointerEvents !== 'none' || c.width !== '1px' || c.height !== '1px' || s.tabIndex !== -1; });
          return { select: ss.length, btn: document.querySelectorAll('.apick-btn').length, bad: bad.length };
        }""")

    def sheet_info(page):
        return page.evaluate("""() => {
          const sh = document.getElementById('apickSheet'); if (!sh) return null;
          const pn = sh.querySelector('.apick-panel'); if (!pn) return null;
          const r = pn.getBoundingClientRect(), cs = getComputedStyle(pn), csh = getComputedStyle(sh);
          const on = sh.querySelector('.apick-item.on .apick-item-name');
          return { vis: !sh.hidden && csh.display !== 'none' && csh.visibility !== 'hidden' && r.width > 0 && r.height > 0,
                   title: (document.getElementById('apickTitle') || {}).textContent || '',
                   items: sh.querySelectorAll('.apick-item').length, left: Math.round(r.left), right: Math.round(r.right),
                   top: Math.round(r.top), bottom: Math.round(r.bottom), vh: innerHeight, vw: innerWidth,
                   bg: cs.backgroundColor, radius: cs.borderTopLeftRadius, on: on ? on.textContent : '' };
        }""")

    def mobile_sheet(pg, label, expect_n, shot_name=None, expect_on=None):
        """모바일 390: 정렬 버튼 → 흰색 바텀시트 하단 밀착 확인 + 스크린샷."""
        pg.locator(".apick-btn").first.scroll_into_view_if_needed()
        pg.wait_for_timeout(200)
        pg.locator(".apick-btn").first.click()
        pg.wait_for_timeout(380)
        info = sheet_info(pg)
        ok = (bool(info) and info["vis"] and info["title"] == "정렬 방식 고르기" and info["items"] == expect_n
              and info["left"] <= 1 and info["right"] >= info["vw"] - 1 and abs(info["bottom"] - info["vh"]) <= 2
              and info["bg"] == "rgb(255, 255, 255)" and (expect_on is None or expect_on in info["on"]))
        check(f"모바일 {label} 정렬 바텀시트 열림 — 흰색·하단 밀착·현재값 체크", ok, info)
        ok2, ov = overflow_ok(pg)
        check(f"모바일 {label} 바텀시트 가로 오버플로 없음", ok2, ov)
        if shot_name:
            shot(pg, shot_name)
        return info

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs())
        errs, failed = [], []

        def wire(page):
            page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
            # Cloudflare RUM 비콘(/cdn-cgi/rum 등)은 페이지 이동 때 자동으로 끊기는 것이라 실패 요청에서 뺀다
            page.on("requestfailed", lambda r: failed.append(f"{r.url} :: {r.failure}") if "/cdn-cgi/" not in r.url else None)

        # ======================= 데스크톱 1440 (위치: 목포) =======================
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1,
                                  geolocation=MOKPO, permissions=["geolocation", "clipboard-read", "clipboard-write"], locale="ko-KR")
        page = ctx.new_page()
        wire(page)
        page.goto(base + "/", wait_until="networkidle")
        page.wait_for_timeout(1500)

        check("홈 h1", "학원" in page.locator("h1").inner_text(), page.locator("h1").inner_text().replace("\n", " "))
        check("홈 브랜드 워드마크", page.locator(".brand").inner_text().strip() == BRAND, page.locator(".brand").inner_text().strip())
        check("홈 title 브랜드", BRAND in page.title(), page.title())
        check("og:site_name 브랜드", page.locator('meta[property="og:site_name"]').get_attribute("content") == BRAND)
        sb = page.eval_on_selector("#q", "e => { const r=e.getBoundingClientRect(), s=getComputedStyle(e); return {h:r.height, fs:s.fontSize, mh:s.minHeight}; }")
        check("홈 큰 검색창 48px 이상·16px", sb["h"] >= 48 and sb["fs"] == "16px", sb)
        stat = page.locator(".quick-stats").inner_text()
        check("홈 통계(138,459곳)", "138,459" in stat, stat.replace("\n", " ")[:80])
        pri_n = page.locator("#priorityGrid .region-chip").count()
        pri_txt = page.locator("#priorityGrid .region-chip").first.inner_text()
        check("전남·광주 우선 지역 칩 27개", pri_n == 27 and "목포시" in page.locator("#priorityGrid").inner_text(), f"{pri_n}개·첫칩 {pri_txt}")
        chips_total = page.locator(".sido-block .region-chip").count()
        check("전국 시·군·구 칩 233개", chips_total == 233, chips_total)
        subj_n = page.locator(".subjcard").count()
        check("과목별로 찾기 카드", subj_n >= 6, f"{subj_n}개")
        # 지우기 버튼
        page.fill("#q", "수학")
        page.wait_for_timeout(400)
        check("검색 드롭다운 열림", page.locator("#qd").is_visible())
        page.click('[data-clear="q"]')
        page.wait_for_timeout(200)
        check("검색창 × 지우기", page.input_value("#q") == "")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        # 위치 바 (권한 허용 → 무음 자동 좌표 → 목포시)
        try:
            page.wait_for_function("() => { const e=document.querySelector('[data-locbar] .locbadge.on'); return e && e.textContent.includes('목포시'); }", timeout=8000)
            loc_on = True
        except Exception:
            loc_on = False
        loc_txt = page.locator("[data-locbar]").first.inner_text().replace("\n", " ")
        check("내 위치 기준 자동 연결 · 목포시", loc_on and "현재 위치 기준" in loc_txt and "목포시" in loc_txt, loc_txt)
        near_txt = page.locator("#nearHome").inner_text().replace("\n", " ")
        check("홈 내 주변 바로가기 카드", page.locator("#nearHome").is_visible() and "목포시" in near_txt and "수학" in near_txt, near_txt[:100])
        # 위치 토글
        page.locator('[data-loctog="nation"]').first.click()
        page.wait_for_timeout(350)
        off_txt = page.locator("[data-locbar]").first.inner_text().replace("\n", " ")
        check("전국 보기 전환", "전국 기준으로 보는 중" in off_txt, off_txt[:70])
        page.locator('[data-loctog="near"]').first.click()
        page.wait_for_timeout(350)
        on_txt = page.locator("[data-locbar]").first.inner_text().replace("\n", " ")
        check("내 위치 기준으로 복귀", "현재 위치 기준" in on_txt and "목포시" in on_txt, on_txt[:70])
        # 검색 드롭다운 시나리오
        searches = {}
        for qq, expect_slug, expect_q in [("목포 수학", "전라남도-목포시", "수학"), ("수학", "전라남도-목포시", "수학"),
                                           ("옥암동", "전라남도-목포시", "옥암동"), ("피아노", "전라남도-목포시", "피아노"),
                                           ("독서실", "전라남도-목포시", "독서실")]:
            page.fill("#q", qq)
            page.wait_for_timeout(500)
            links = page.locator("#qd a")
            first = unq(links.first.get_attribute("href")) if links.count() else ""
            ftxt = links.first.inner_text().replace("\n", " ") if links.count() else ""
            ok = links.count() > 0 and f"/region/{expect_slug}" in first and ".html" not in first and f"q={expect_q}" in first
            if qq == "수학":
                ok = ok and "목포시" in ftxt and "📍" in ftxt
            check(f"검색 '{qq}' → {expect_slug} ?q={expect_q}", ok, f"{first} · {ftxt[:60]}")
            searches[qq] = ftxt
        page.fill("#q", "강남구 영어")
        page.wait_for_timeout(500)
        g_first = unq(page.locator("#qd a").first.get_attribute("href"))
        check("검색 '강남구 영어' → 강남구 ?q=영어", "/region/서울특별시-강남구" in g_first and ".html" not in g_first and "q=영어" in g_first, g_first)
        # 과목 카드 클릭 → 검색창 채워짐 + 드롭다운
        page.fill("#q", "")
        page.wait_for_timeout(200)
        page.locator('.subjcard[data-q="수학"]').click()
        page.wait_for_timeout(500)
        check("과목 카드 클릭 → 검색 실행", page.input_value("#q") == "수학" and page.locator("#qd").is_visible() and page.locator("#qd a").count() > 0)
        page.fill("#q", "")
        page.wait_for_timeout(200)
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        # 지역 빠른 필터
        page.fill("#rq", "목포")
        page.wait_for_timeout(300)
        vis_chips = page.locator(".sido-block .region-chip:not(.hide)")
        vis_names = [vis_chips.nth(i).inner_text() for i in range(vis_chips.count())]
        check("지역 빠른 필터 '목포'", vis_chips.count() >= 1 and all("목포" in n for n in vis_names), f"{vis_chips.count()}개: {vis_names[:3]}")
        page.click('[data-clear="rq"]')
        page.wait_for_timeout(200)
        # 푸터
        ft = page.locator("footer").inner_text()
        # 2026-12-22 전남포스트 분리 — 본지 링크(jeonnampost.kr 루트)는 두지 않고 생활포털 교차링크 17곳만 둔다
        ft_hrefs = page.locator("footer a").evaluate_all("els => els.map(e => e.getAttribute('href') || '')")
        jp_root = [h for h in ft_hrefs if "jeonnampost.kr" in h and not h.startswith("https://")]
        check("푸터 이메일·브랜드·전남포스트 루트 링크 없음(분리)", "champ8@naver.com" in ft and BRAND in ft and not jp_root and "17개 생활 정보 사이트" in ft, f"{len(ft)}자 · jp_root={jp_root[:3]}")
        shot(page, "01-home-desktop")
        shot(page, "02-home-desktop-full", full=True)

        # 검색 결과 클릭 → 목포시 ?q=수학
        page.fill("#q", "목포 수학")
        page.wait_for_timeout(500)
        page.locator("#qd a").first.click()
        page.wait_for_load_state("networkidle")
        wait_cards(page)
        page.wait_for_timeout(400)
        check("검색 클릭 → 목포시 딥링크 이동", "목포시" in page.locator("h1").inner_text() and "q=" in page.url, unq(page.url)[-60:])
        rc_deep = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 ?q=수학 결과 수", page.input_value("#q") == "수학" and 0 < int(rc_deep) < 504, f"수학 → {rc_deep}곳 / 전체 504곳")
        report["metrics"]["mokpo_math"] = int(rc_deep)

        # ======================= 목포시 페이지 =======================
        h1 = page.locator("h1").inner_text()
        check("목포시 h1", "목포시" in h1 and "학원" in h1, h1.replace("\n", " ")[:60])
        # 2026-12-24 순서: 검색 결과 목록 → 과목별 평균 대비 차트 → 분야별 시세 차트(아래에 배치)
        ordr = page.evaluate("""() => { const top = s => { const e = document.querySelector(s); return e ? Math.round(e.getBoundingClientRect().top + scrollY) : null; };
          return {list: top('#list'), more: top('#more'), subj: top('.subjchart'), chart: top('.chartcard'), cards: document.querySelectorAll('#list .ac-card').length}; }""")
        check("지역 페이지 순서: 검색 결과 목록 → 교습비 차트 두 개(아래)", ordr["list"] is not None and ordr["subj"] is not None and ordr["chart"] is not None and ordr["cards"] > 0 and ordr["list"] < ordr["subj"] < ordr["chart"], ordr)
        # 차트
        rows = page.locator(".chart-row")
        chart_txt = page.locator(".chartcard").inner_text().replace("\n", " ")
        check("분야별 교습비 시세 차트 6개 분류", rows.count() == 6 and "입시·보습" in chart_txt and "예체능" in chart_txt and "원" in chart_txt and "독서실 일일권 제외" in chart_txt, f"{rows.count()}행")
        bar_w = page.eval_on_selector(".chart-bar i", "e => e.getBoundingClientRect().width")
        check("시세 막대 렌더", bar_w > 10, f"{bar_w:.0f}px")
        # 동네 칩
        dchips = page.locator(".dchip")
        dchip_txt = [dchips.nth(i).inner_text().replace("\n", " ") for i in range(dchips.count())]
        check("동네 칩 10개 내외 + 옥암동", dchips.count() >= 10 and any("옥암동" in t for t in dchip_txt) and any("상동" in t for t in dchip_txt), f"{dchips.count()}개: {dchip_txt[:4]}")
        # 스마트 칩
        smart_txt = [page.locator(".schip").nth(i).inner_text() for i in range(page.locator(".schip").count())]
        check("스마트 칩 6종", page.locator(".schip").count() == 6 and all(k in " ".join(smart_txt) for k in ["유아·초등", "중·고등", "영어·수학", "예체능", "코딩", "독서실 제외"]), smart_txt)
        # 검색 초기화
        page.fill("#q", "")
        page.wait_for_timeout(450)
        rc_all = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 전체 목록 504곳", int(rc_all) == 504, rc_all)
        shot(page, "03-mokpo-desktop-top")
        # 동네 필터
        page.locator('.dchip[data-dong="옥암동"]').click()
        page.wait_for_timeout(450)
        rc_dong = page.locator("#resultCount").inner_text().replace(",", "")
        first_meta = page.locator(".ac-card .ac-meta").first.inner_text()
        check("동네 칩 '옥암동' 필터", int(rc_dong) == 144 and "옥암동" in first_meta, f"{rc_dong}곳 · {first_meta}")
        shot(page, "04-mokpo-dong-okam")
        page.locator('.dchip[data-dong=""]').click()
        page.wait_for_timeout(350)
        # 독서실 제외
        page.locator('.schip[data-smart="rd"]').click()
        page.wait_for_timeout(400)
        rc_nord = page.locator("#resultCount").inner_text().replace(",", "")
        rd_badge = page.locator(".ac-card .badge", has_text="독서실").count()
        check("스마트 필터 '독서실 제외'", 0 < int(rc_nord) < 504 and rd_badge == 0, f"504 → {rc_nord}곳 · 독서실 배지 {rd_badge}")
        page.locator('.schip[data-smart="rd"]').click()
        page.wait_for_timeout(350)
        # 유아·초등
        page.locator('.schip[data-smart="elem"]').click()
        page.wait_for_timeout(400)
        rc_elem = page.locator("#resultCount").inner_text().replace(",", "")
        check("스마트 필터 '유아·초등'", 0 < int(rc_elem) < 504, f"{rc_elem}곳")
        page.locator('.schip[data-smart="elem"]').click()
        page.wait_for_timeout(350)
        # 분류 필터
        page.locator('.fbtn[data-cat="예체능"]').click()
        page.wait_for_timeout(400)
        rc_art = page.locator("#resultCount").inner_text().replace(",", "")
        first_cat = page.locator(".ac-card .ac-top .badge").first.inner_text()
        check("분류 필터 '예체능'", int(rc_art) == 146 and first_cat == "예체능", f"{rc_art}곳 · {first_cat}")
        page.locator('.fbtn[data-cat="ALL"]').click()
        page.wait_for_timeout(350)
        # 정렬
        page.select_option("#sort", "price_desc")
        page.wait_for_timeout(400)
        first_desc = page.locator(".ac-card .ac-price").first.inner_text()
        page.select_option("#sort", "price_asc")
        page.wait_for_timeout(400)
        first_asc = page.locator(".ac-card .ac-price").first.inner_text()
        check("정렬(교습비 높은순/낮은순)", "원" in first_desc and "원" in first_asc and first_desc != first_asc, f"{first_desc} vs {first_asc}")
        # 커스텀 정렬 피커(APicker) — 네이티브 select 숨김 + 깔끔한 버튼 + 흰색 모달
        cv = picker_cover(page)
        pbtn = page.locator(".apick-btn").first.inner_text().replace("\n", " ")
        check("학원 정렬: 네이티브 select 숨김 + 커스텀 버튼(APicker)", cv["select"] == 1 and cv["btn"] == 1 and cv["bad"] == 0 and "정렬" in pbtn and "교습비 낮은순" in pbtn, f"{cv} · {pbtn}")
        page.locator(".apick-btn").first.click()
        page.wait_for_timeout(380)
        dinfo = sheet_info(page)
        check("데스크톱 정렬 모달(APicker) 열림 — 흰색 모달 가운데", bool(dinfo) and dinfo["vis"] and dinfo["title"] == "정렬 방식 고르기" and dinfo["items"] == 4
              and abs((dinfo["left"] + dinfo["right"]) / 2 - dinfo["vw"] / 2) <= 2 and dinfo["bottom"] < dinfo["vh"] - 60
              and dinfo["right"] - dinfo["left"] <= 480 and dinfo["bg"] == "rgb(255, 255, 255)", dinfo)
        shot(page, "60-desktop-sort-modal")
        page.locator("#apickSheet .apick-item", has_text="이름순").first.click()
        page.wait_for_timeout(450)
        pk2 = page.evaluate("""() => ({open: !document.getElementById('apickSheet').hidden, val: document.getElementById('sort').value, btn: document.querySelector('.apick-btn').innerText.replace(/\\n/g,' '), first: (document.querySelector('#list .ac-card .ac-name')||{}).textContent||''})""")
        check("모달에서 '이름순' 선택 → 값·버튼·목록 반영 후 닫힘", (not pk2["open"]) and pk2["val"] == "name" and "이름순" in pk2["btn"] and pk2["first"].strip() != "", pk2)
        page.locator(".apick-btn").first.click()
        page.wait_for_timeout(300)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check("정렬 모달 Esc 닫기", (not page.locator("#apickSheet").is_visible()) and page.evaluate("!document.body.classList.contains('modal-open')"))
        page.select_option("#sort", "price_asc")
        page.wait_for_timeout(400)
        page.check("#feeOnly")
        page.wait_for_timeout(400)
        rc_fee = page.locator("#resultCount").inner_text().replace(",", "")
        check("교습비 공개만 토글", 0 < int(rc_fee) < 504, f"{rc_fee}곳")
        page.uncheck("#feeOnly")
        page.wait_for_timeout(350)
        # 로컬 검색 (동네 우선 + 옥암동 수학)
        page.fill("#q", "옥암동 수학")
        page.wait_for_timeout(450)
        rc_local = page.locator("#resultCount").inner_text().replace(",", "")
        check("로컬 검색 '옥암동 수학'", 0 < int(rc_local) <= 144 and all("옥암동" in page.locator(".ac-card .ac-meta").nth(i).inner_text() for i in range(min(3, page.locator(".ac-card").count()))), f"{rc_local}곳")
        shot(page, "05-mokpo-local-search")
        page.click("#resetBtn")
        page.wait_for_timeout(400)
        check("필터 초기화 버튼", page.input_value("#q") == "" and page.locator("#resultCount").inner_text().replace(",", "") == "504")

        # ---- ⚖️ 비교함 ----
        cards = page.locator("#list .ac-card")
        first_name = cards.nth(0).locator(".ac-name").inner_text()
        second_name = cards.nth(1).locator(".ac-name").inner_text()
        cards.nth(0).locator("[data-cmp-toggle]").click()
        page.wait_for_timeout(250)
        cards.nth(1).locator("[data-cmp-toggle]").click()
        page.wait_for_timeout(300)
        tray_visible = page.locator("#cmpTray").is_visible()
        tray_n = page.locator("#ctrayN").inner_text()
        go_txt = page.locator("#ctrayGo").inner_text()
        check("비교함 담기 → 하단 바", tray_visible and tray_n == "2" and "2곳" in go_txt and "비교 중" in cards.nth(0).locator("[data-cmp-toggle]").inner_text(), f"{tray_n}곳 · {go_txt}")
        shot(page, "06-mokpo-compare-tray")
        page.locator("#ctrayGo").click()
        page.wait_for_timeout(400)
        cols = page.locator("#cmpModal .cmpcol")
        mtxt = page.locator("#cmpModal").inner_text().replace("\n", " ")
        modal_fields = all(k in mtxt for k in ["분류", "과정 수", "교습비 최저 ~ 최고", "교습비 출처", "정원", "동네", "전화", "네이버지도", "카카오맵"])
        check("비교 모달 (2곳 나란히)", (not page.locator("#cmpModal").get_attribute("hidden") is not None) and cols.count() == 2 and modal_fields and first_name[:6] in mtxt and second_name[:6] in mtxt, f"{cols.count()}열 · {first_name[:12]} / {second_name[:12]}")
        check("비교 모달 최저 표시", page.locator("#cmpModal .cmp-price b").count() >= 2, page.locator("#cmpModal .cmp-price b").first.inner_text())
        shot(page, "07-mokpo-compare-modal")
        page.locator("#cmpModal .cmodal-x").click()
        page.wait_for_timeout(250)
        # 3곳째도 담기 (최대 4)
        cards.nth(2).locator("[data-cmp-toggle]").click()
        page.wait_for_timeout(200)
        check("비교함 3곳째 담기", page.locator("#ctrayN").inner_text() == "3")

        # ---- 상세 모달 + 찜/메모 ----
        cards.nth(0).locator(".ac-main").click()
        page.wait_for_timeout(500)
        dlg_open = page.evaluate("document.getElementById('detail').open")
        dname = page.locator("#dName").inner_text()
        fees_n = page.locator("#dFees tbody tr").count()
        info_n = page.locator("#dInfo tr").count()
        dlg_txt = page.locator("#detail").text_content() or ""
        check("상세 모달 열림", bool(dlg_open) and len(dname) > 0, dname)
        check("상세 모달 과정별 교습비 표", fees_n > 0 and info_n == 8, f"과정 {fees_n}행 · 기본정보 {info_n}행")
        check("상세 모달 교습비 해석 안내(일일권)", "교습비 해석 안내" in dlg_txt and "일일권" in dlg_txt and "월 단위" in dlg_txt)
        check("상세 모달 상담 체크리스트 5가지", "학원 상담 전 체크리스트 5가지" in dlg_txt and "기타경비 6종" in dlg_txt and "최근 교습비" in dlg_txt)
        tel_href = page.locator("#dTel").get_attribute("href")
        mapn = page.locator("#dMapN").get_attribute("href")
        mapk = page.locator("#dMapK").get_attribute("href")
        check("상세 모달 전화·네이버지도·카카오맵", (tel_href or "").startswith("tel:") and "map.naver.com" in (mapn or "") and "map.kakao.com" in (mapk or ""), f"{tel_href} · {mapn[:40]}")
        page.locator("#detail .checklist summary").click()
        page.wait_for_timeout(200)
        check("상세 모달 체크리스트 펼침", page.locator("#detail .checklist").get_attribute("open") is not None)
        page.locator("#detail .guide summary").click()
        page.wait_for_timeout(150)
        page.evaluate("document.querySelector('#detail .dlg-inner').scrollTop = 0")
        page.wait_for_timeout(200)
        shot(page, "08-mokpo-detail-modal")
        page.evaluate("document.querySelector('#detail .dlg-inner').scrollTop = document.querySelector('#detail .dlg-inner').scrollHeight")
        page.wait_for_timeout(250)
        shot(page, "08b-mokpo-detail-modal-bottom")
        page.evaluate("document.querySelector('#detail .dlg-inner').scrollTop = 0")
        page.wait_for_timeout(150)
        # 찜 + 메모
        page.click("#dFav")
        page.wait_for_timeout(250)
        check("상세 모달 ★ 찜", "찜됨" in page.locator("#dFav").inner_text())
        page.fill("#dNote", "레벨테스트 12/27 4시 · 셔틀 확인")
        page.wait_for_timeout(250)
        # 링크 복사
        page.click("#dShare")
        page.wait_for_timeout(350)
        toast_txt = page.locator("#aaToast").inner_text() if page.locator("#aaToast").count() else ""
        check("상세 모달 링크 복사 토스트", "복사" in toast_txt, toast_txt)
        page.click("#dClose")
        page.wait_for_timeout(250)
        check("상세 모달 닫힘", not page.evaluate("document.getElementById('detail').open"))

        # ---- ★ 찜 모달 (데스크톱 상단 버튼) ----
        check("상단 찜/비교 버튼 표시", page.locator(".top-pill[data-open-favs]").is_visible() and page.locator(".top-pill[data-open-compare]").is_visible())
        page.locator(".top-pill[data-open-favs]").first.click()
        page.wait_for_timeout(400)
        fav_items = page.locator("#favModal .favitem")
        fav_txt = page.locator("#favModal").inner_text().replace("\n", " ")
        note_val = page.locator("#favModal .fav-note").first.input_value() if fav_items.count() else ""
        check("★ 찜한 학원 모달", page.locator("#favModal").is_visible() and fav_items.count() == 1 and dname[:6] in fav_txt and "1곳" in page.locator("#favModalN").inner_text(), f"{fav_items.count()}개")
        check("상담 메모 저장 표시", "레벨테스트" in note_val and "셔틀" in note_val, note_val)
        page.fill("#favModal .fav-note", "레벨테스트 12/27 4시 · 셔틀 확인 · 형제 할인 문의")
        page.wait_for_timeout(250)
        shot(page, "09-mokpo-favorites-modal")
        page.locator("#favModal .cmodal-x").click()
        page.wait_for_timeout(200)

        # 새로고침 후 저장 유지 확인
        page.reload(wait_until="networkidle")
        wait_cards(page)
        page.wait_for_timeout(500)
        tray_after = page.locator("#ctrayN").inner_text()
        check("새로고침 후 비교함 유지 (3곳)", page.locator("#cmpTray").is_visible() and tray_after == "3", f"{tray_after}곳")
        page.locator(".top-pill[data-open-favs]").first.click()
        page.wait_for_timeout(400)
        note_after = page.locator("#favModal .fav-note").first.input_value()
        check("새로고침 후 찜·메모 유지", page.locator("#favModal .favitem").count() == 1 and "형제 할인" in note_after, note_after)
        page.locator("#favModal .cmodal-x").click()
        page.wait_for_timeout(200)
        # 비교함 비우기
        page.locator("#ctrayGo").click()
        page.wait_for_timeout(350)
        check("새로고침 후 비교 모달 3곳", page.locator("#cmpModal .cmpcol").count() == 3)
        page.locator("#cmpModal [data-cmp-clear]").click()
        page.wait_for_timeout(300)
        check("비교함 비우기", not page.locator("#cmpTray").is_visible() and page.locator("#cmpModal").get_attribute("hidden") is not None)

        # ---- 해시 딥링크 ----
        first_id = page.locator("#list .ac-card").first.get_attribute("data-id")
        page.goto(f"{base}/region/{q('전라남도-목포시')}.html#{q(first_id)}", wait_until="networkidle")
        wait_cards(page)
        page.wait_for_timeout(600)
        check("해시 딥링크 → 상세 모달", bool(page.evaluate("document.getElementById('detail').open")) and page.locator("#dName").inner_text() == first_name, first_id)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check("ESC 로 모달 닫힘", not page.evaluate("document.getElementById('detail').open"))

        # ---- 헤더 전역 검색(#gs) ----
        page.fill("#gs", "강남구 영어")
        page.wait_for_timeout(500)
        gs_visible = page.locator("#gsd").is_visible()
        gs_first = unq(page.locator("#gsd a").first.get_attribute("href")) if page.locator("#gsd a").count() else ""
        check("헤더 전역 검색(#gs) '강남구 영어'", gs_visible and "/region/서울특별시-강남구" in gs_first and ".html" not in gs_first and "q=영어" in gs_first, gs_first)
        page.click('[data-clear="gs"]')
        page.wait_for_timeout(200)
        check("헤더 검색 × 지우기", page.input_value("#gs") == "")

        # ---- 강남구 페이지 ----
        page.goto(f"{base}/region/{q('서울특별시-강남구')}.html", wait_until="networkidle")
        wait_cards(page)
        page.wait_for_timeout(600)
        rc_g = page.locator("#resultCount").inner_text().replace(",", "")
        check("강남구 페이지 로딩", int(rc_g) == 3445, f"{rc_g}곳")
        loc_link = page.locator("[data-locbar] a.loctab")
        check("지역 페이지 '내 위치 가까운 목포시 보기' 링크", loc_link.count() == 1 and "목포시" in loc_link.first.inner_text(), loc_link.first.inner_text() if loc_link.count() else "")
        near_block = page.locator(".related").inner_text().replace("\n", " ")
        check("가까운 시·군·구 안내", "가까운 시·군·구" in near_block and "서초구" in near_block, near_block[:80])
        page.fill("#q", "대치동 수학")
        page.wait_for_timeout(500)
        rc_g2 = page.locator("#resultCount").inner_text().replace(",", "")
        check("강남구 '대치동 수학' 검색", 0 < int(rc_g2) < 3445, f"{rc_g} → {rc_g2}곳")
        shot(page, "10-gangnam-desktop")
        page.fill("#q", "")
        page.wait_for_timeout(400)
        page.locator("#list .ac-card .ac-main").first.click()
        page.wait_for_timeout(450)
        check("강남구 상세 모달", page.evaluate("document.getElementById('detail').open") and page.locator("#dFees tbody tr").count() > 0)
        page.keyboard.press("Escape")

        # ======================= 5탭 통합 플랫폼 =======================
        page.goto(base + "/", wait_until="networkidle")
        page.wait_for_timeout(700)
        ptabs = page.locator(".ptabs .ptab")
        pt_txt = page.locator(".ptabs").inner_text().replace("\n", " ")
        check("홈 6개 캠퍼스 메뉴(학교·급식·학원·돌봄·안전·도서관·유치원)", ptabs.count() == 6 and all(k in pt_txt for k in ["학교·급식", "학원·교습비", "돌봄", "안전", "도서관", "유치원"]), pt_txt[:96])
        check("홈 통합 탭 바로가기 카드 5개", page.locator(".tabcard").count() == 5, page.locator(".tabcard").count())
        shot(page, "24-home-5tabs")
        page.fill("#q", "목포고")
        page.wait_for_timeout(650)
        qd_hrefs = [unq(page.locator("#qd a").nth(i).get_attribute("href")) for i in range(page.locator("#qd a").count())]
        check("통합 검색 '목포고' → 학교 결과(상세 모달 딥링크)", any("/schools/전라남도-목포시" in h and ".html" not in h and ("q=목포고" in h or "#" in h) for h in qd_hrefs), qd_hrefs[:3])
        page.fill("#q", "태권도")
        page.wait_for_timeout(650)
        qd_hrefs = [unq(page.locator("#qd a").nth(i).get_attribute("href")) for i in range(page.locator("#qd a").count())]
        check("통합 검색 '태권도' → 체육시설 결과", any("/care-sports/" in h and "q=태권도" in h for h in qd_hrefs), qd_hrefs[:4])
        page.fill("#q", "초등돌봄교실")
        page.wait_for_timeout(650)
        qd_hrefs = [unq(page.locator("#qd a").nth(i).get_attribute("href")) for i in range(page.locator("#qd a").count())]
        check("통합 검색 '초등돌봄교실' → 돌봄·아동센터 결과", any("/care/" in h and "q=" in h for h in qd_hrefs), qd_hrefs[:3])
        page.fill("#q", "유치원")
        page.wait_for_timeout(650)
        qd_hrefs = [unq(page.locator("#qd a").nth(i).get_attribute("href")) for i in range(page.locator("#qd a").count())]
        check("통합 검색 '유치원' → 유치원 결과", any("/kids/" in h for h in qd_hrefs), qd_hrefs[:3])
        page.fill("#q", "")
        page.wait_for_timeout(200)
        page.keyboard.press("Escape")

        # ---- /schools/ ----
        page.goto(base + "/schools/", wait_until="networkidle")
        page.wait_for_timeout(900)
        check("/schools/ 페이지", "학교" in page.locator("h1").inner_text(), page.locator("h1").inner_text().replace("\n", " ")[:50])
        stq = page.locator(".quick-stats").inner_text().replace("\n", " ")
        check("/schools/ 통계(전국 12,533곳)", "12,533" in stq, stq[:90])
        check("/schools/ 전남·광주 우선 칩 27", page.locator("#priorityGrid .region-chip").count() == 27, page.locator("#priorityGrid .region-chip").count())
        check("/schools/ 내 주변 카드(목포시)", page.locator("#nearHome").is_visible() and "목포시" in page.locator("#nearHome").inner_text(), page.locator("#nearHome").inner_text().replace("\n", " ")[:70])
        shot(page, "25-schools-index")
        page.goto(base + "/schools/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        page.wait_for_timeout(900)
        page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        scount = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 학교 목록 73곳", scount == "73" and page.locator("#list .ac-card").count() >= 10, f"{scount}곳")
        first_school = page.locator("#list .ac-card .ac-name").first.inner_text()
        ltxt = page.locator("#list").inner_text()
        check("학교 카드 급식·학사 미리보기", ("오늘" in ltxt) or ("📅" in ltxt), ltxt[:80].replace("\n", " "))
        page.locator("#list .ac-card .ac-main").first.click()
        page.wait_for_timeout(550)
        dlg_txt = page.locator("#detail").text_content() or ""
        check("학교 상세 모달(급식·학사·기본정보)", page.evaluate("document.getElementById('detail').open") and "급식" in dlg_txt and "학사일정" in dlg_txt and "기본 정보" in dlg_txt and page.locator("#dInfo tr").count() >= 9, first_school)
        n_meals = page.locator("#dMeals .dlg-meal-day").count()
        n_sched = page.locator("#dSched .sched-item").count()
        check("학교 상세 모달 급식·일정 내용", n_meals >= 1 and n_sched >= 1, f"급식 {n_meals}일 · 일정 {n_sched}건")
        shot(page, "26-schools-mokpo-detail")
        # --- 학교 탭 풀세트: D-day·학급/학생/교원·시간표·학교알리미 공시·알레르기 툴팁 ---
        n_dd = page.locator("#dDday .dd").count()
        check("학교 상세 D-day 배지", n_dd >= 1 and ("D-" in page.locator("#dDday").inner_text() or "D-day" in page.locator("#dDday").inner_text()), page.locator("#dDday").inner_text().replace("\n", " ")[:80])
        n_sic = page.locator("#dClass .si-card").count()
        check("학교 상세 학급·학생·교원", n_sic >= 2 and ("학생" in page.locator("#dClass").inner_text() and "교원" in page.locator("#dClass").inner_text()), f"{n_sic}카드 · {page.locator('#dClass .si-tbl tbody tr').count()}학년행")
        n_ttg = page.locator("#dTT .tt-grade").count()
        n_tts = page.locator("#dTT .tt-sub").count()
        check("학교 상세 이번 주 시간표", n_ttg >= 1 and n_tts >= 4, f"{n_ttg}학년 · 과목칩 {n_tts}")
        n_si2 = page.locator("#dSI .si-card").count()
        check("학교 상세 학교알리미 공시(동아리·방과후·급식·수업)", n_si2 >= 1, f"{n_si2}카드 · {page.locator('#dSI').inner_text().replace(chr(10), ' ')[:70]}")
        n_tip = page.locator("#dMeals .al[data-tip]").count()
        check("알레르기 번호 배지·툴팁 속성", n_tip >= 1 and "알레르기" in (page.locator("#dMeals .al[data-tip]").first.get_attribute("data-tip") or ""), page.locator("#dMeals .al[data-tip]").first.get_attribute("data-tip"))
        tip = page.evaluate("() => new Promise(r => { const a=document.querySelector('#dMeals .al'); a.focus(); setTimeout(() => { const cs=getComputedStyle(a,'::after'); r({v:cs.visibility, o:cs.opacity, t:cs.content}); }, 320); })")
        check("알레르기 툴팁 포커스 시 표시", tip["v"] == "visible" and float(tip["o"] or 0) > 0.5, tip)
        shot(page, "26a-schools-tooltip")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        page.locator('.fbtn[data-kind="초등학교"]').click()
        page.wait_for_timeout(400)
        rc_e = page.locator("#resultCount").inner_text().replace(",", "")
        first_kind = page.locator("#list .ac-card .ac-top .badge").first.inner_text()
        check("학교급 필터 '초등학교'", 0 < int(rc_e) < 73 and first_kind == "초등학교", f"{rc_e}곳 · {first_kind}")
        page.locator('.fbtn[data-kind="ALL"]').click()
        page.wait_for_timeout(250)
        page.fill("#q", "목포고")
        page.wait_for_timeout(450)
        check("학교 페이지 로컬 검색 '목포고'", 0 < int(page.locator("#resultCount").inner_text().replace(",", "")) < 73, page.locator("#resultCount").inner_text())
        shot(page, "27-schools-mokpo-list")
        page.click("#resetBtn")
        page.wait_for_timeout(300)
        # --- 내 아이 알레르기 체크(선택·경고·회피 필터·저장) ---
        page.locator("#algToggle").click()
        page.wait_for_timeout(200)
        check("알레르기 체크 패널 19종", page.locator("#algChips .alg-chip").count() == 19 and page.locator("#algPanel").is_visible(), page.locator("#algChips .alg-chip").count())
        page.locator('.alg-chip[data-alg="2"]').click()
        page.locator('.alg-chip[data-alg="1"]').click()
        page.wait_for_timeout(450)
        alg_txt = page.locator("#algCount").inner_text()
        check("알레르기 선택 표시(우유·난류)", page.locator('.alg-chip[aria-pressed="true"]').count() == 2 and "우유" in alg_txt and "난류" in alg_txt, alg_txt)
        warn_cards = page.locator("#list .meal-warn").count()
        today_meal_lines = page.locator("#list .ic-line", has_text="오늘").count()
        # 방학·휴일에는 오늘 급식이 있는 학교가 없어 경고 카드가 안 뜬다(2026-12-25 성탄절 실측 0장) → 그날은 검증 대상 없음으로 통과
        check("알레르기 경고 ⚠️ 카드 표시", warn_cards >= 1 or today_meal_lines == 0,
              f"{warn_cards}장 · 오늘 급식 줄 {today_meal_lines}개" + ("" if today_meal_lines else " (방학·휴일: 오늘 급식 있는 학교 없음)"))
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(800)
        check("알레르기 선택 저장(새로고침 유지)", "우유" in page.locator("#algCount").inner_text() and page.locator('.alg-chip[aria-pressed="true"]').count() == 2, page.locator("#algCount").inner_text())
        before = int(page.locator("#resultCount").inner_text().replace(",", ""))
        page.locator("#algAvoid").check()
        page.wait_for_timeout(450)
        after = int(page.locator("#resultCount").inner_text().replace(",", ""))
        check("알레르기 회피 필터(오늘 해당 학교 숨김)", after < before and "알레르기" in page.locator("#activeFilters").inner_text(), f"{before}→{after}")
        shot(page, "27a-schools-allergy-filter")
        page.locator("#algClear").click()
        page.wait_for_timeout(450)
        check("알레르기 선택 해제", page.locator('.alg-chip[aria-pressed="true"]').count() == 0 and page.locator("#resultCount").inner_text().replace(",", "") == "73", page.locator("#resultCount").inner_text())
        if page.locator("#algPanel").is_visible():
            page.locator("#algToggle").click()
            page.wait_for_timeout(150)
        # ★ 찜 — 학교 카드·상세 모달
        scards = page.locator("#list .ac-card")
        scards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        scards.nth(0).locator("[data-fav-toggle]").click()
        page.wait_for_timeout(300)
        s1 = scards.nth(0).locator(".ac-name").inner_text()
        s_cnt = page.locator(".top-pill[data-open-favs] [data-fav-count]").inner_text()
        check("학교 카드 ★ 찜 추가", scards.nth(0).locator("[data-fav-toggle]").inner_text() == "★ 찜됨" and scards.nth(0).locator("[data-fav-toggle]").get_attribute("aria-pressed") == "true" and s_cnt == "2", f"{s1} · 찜 합계 {s_cnt}")
        shot(page, "40-schools-card-fav")
        scards.nth(1).locator(".ac-main").click()
        page.wait_for_timeout(500)
        check("학교 상세 모달 ★ 찜 버튼", page.locator("#dFav").is_visible() and "찜하기" in page.locator("#dFav").inner_text(), page.locator("#dFav").inner_text())
        page.locator("#dFav").click()
        page.wait_for_timeout(300)
        check("학교 상세 모달 ★ 찜", "찜됨" in page.locator("#dFav").inner_text(), page.locator("#dFav").inner_text())
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)

        # ---- /kids/ ----
        page.goto(base + "/kids/", wait_until="networkidle")
        page.wait_for_timeout(900)
        check("/kids/ 페이지", "유치원" in page.locator("h1").inner_text(), page.locator("h1").inner_text().replace("\n", " ")[:50])
        check("/kids/ 통계(전국 8,111곳)", "8,111" in page.locator(".quick-stats").inner_text().replace(" ", ""), page.locator(".quick-stats").inner_text().replace("\n", " ")[:90])
        check("/kids/ 내 주변 카드(목포시)", page.locator("#nearHome").is_visible() and "목포시" in page.locator("#nearHome").inner_text(), page.locator("#nearHome").inner_text().replace("\n", " ")[:70])
        shot(page, "28-kids-index")
        page.goto(base + "/kids/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        page.wait_for_timeout(900)
        page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        kcount = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 유치원 목록", int(kcount) > 20 and page.locator("#list .ac-card").count() >= 10, f"{kcount}곳")
        page.locator("#list .ac-card .ac-main").first.click()
        page.wait_for_timeout(550)
        kdlg = page.locator("#detail").text_content() or ""
        check("유치원 상세 모달(학급·원아·운영)", page.evaluate("document.getElementById('detail').open") and "연령별 학급" in kdlg and "운영 현황" in kdlg and page.locator("#dClass tr").count() >= 5, page.locator("#dName").inner_text())
        shot(page, "29-kids-mokpo-detail")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        # ★ 찜 — 유치원 카드 ★ 찜
        kcards = page.locator("#list .ac-card")
        kcards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        kcards.nth(0).locator("[data-fav-toggle]").click()
        page.wait_for_timeout(300)
        k_cnt = page.locator(".top-pill[data-open-favs] [data-fav-count]").inner_text()
        check("유치원 카드 ★ 찜 추가", kcards.nth(0).locator("[data-fav-toggle]").inner_text() == "★ 찜됨" and k_cnt == "4", f"찜 합계 {k_cnt}")
        shot(page, "41-kids-card-fav")
        page.locator('.schip[data-smart="bus"]').click()
        page.wait_for_timeout(400)
        rc_bus = page.locator("#resultCount").inner_text().replace(",", "")
        check("유치원 필터 '통학차량 운행'", 0 < int(rc_bus) < int(kcount), f"{kcount} → {rc_bus}곳")
        shot(page, "30-kids-mokpo-list")
        page.click("#resetBtn")
        page.wait_for_timeout(250)

        # ---- /library/ ----
        page.goto(base + "/library/", wait_until="networkidle")
        page.wait_for_timeout(900)
        check("/library/ 페이지", "도서관" in page.locator("h1").inner_text())
        check("/library/ 통계(전국 3,627곳)", "3,627" in page.locator(".quick-stats").inner_text().replace(" ", ""), page.locator(".quick-stats").inner_text().replace("\n", " ")[:90])
        shot(page, "31-library-index")
        page.goto(base + "/library/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        page.wait_for_timeout(900)
        page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        lcount = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 도서관 목록", int(lcount) >= 10, f"{lcount}곳")
        page.locator("#list .ac-card .ac-main").first.click()
        page.wait_for_timeout(550)
        ldlg = page.locator("#detail").text_content() or ""
        check("도서관 상세 모달(운영시간·열람석)", page.evaluate("document.getElementById('detail').open") and "열람좌석" in ldlg and "대출 가능" in ldlg, page.locator("#dName").inner_text())
        shot(page, "32-library-mokpo-detail")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        # ★ 찜 — 도서관 카드 ★ 찜
        lcards = page.locator("#list .ac-card")
        lcards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        lcards.nth(0).locator("[data-fav-toggle]").click()
        page.wait_for_timeout(300)
        l_cnt = page.locator(".top-pill[data-open-favs] [data-fav-count]").inner_text()
        check("도서관 카드 ★ 찜 추가", lcards.nth(0).locator("[data-fav-toggle]").inner_text() == "★ 찜됨" and l_cnt == "5", f"찜 합계 {l_cnt}")
        shot(page, "42-library-card-fav")
        page.locator('.fbtn[data-type="공공도서관"]').click()
        page.wait_for_timeout(400)
        rc_pub = page.locator("#resultCount").inner_text().replace(",", "")
        check("도서관 유형 필터 '공공도서관'", 0 < int(rc_pub) <= int(lcount), f"{lcount} → {rc_pub}곳")
        shot(page, "33-library-mokpo-list")
        page.click("#resetBtn")
        page.wait_for_timeout(250)

        # ---- /care/ (🧸 돌봄·아동센터 전용 탭) ----
        page.goto(base + "/care/", wait_until="networkidle")
        page.wait_for_timeout(900)
        check("/care/ 돌봄·아동센터 페이지", "돌봄" in page.locator("h1").inner_text(), page.locator("h1").inner_text().replace("\n", " ")[:60])
        dq = page.locator(".quick-stats").inner_text().replace("\n", " ")
        check("/care/ 통계(돌봄·아동센터 9,628곳)", "9,628" in dq.replace(" ", "") and all(k in dq for k in ["지역아동센터", "초등돌봄교실", "공동육아나눔터", "아이돌봄서비스", "틈새돌봄", "청소년수련시설"]), dq[:140])
        shot(page, "34a-dolbom-index")
        page.goto(base + "/care/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        page.wait_for_timeout(900)
        page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        dcount = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 돌봄·아동센터 목록", int(dcount) == 34, f"{dcount}곳")
        dchips = page.locator(".fbtn")
        dchip_txt = " ".join(dchips.nth(i).inner_text().replace("\n", " ") for i in range(dchips.count()))
        check("돌봄 유형 칩(전체·초등돌봄교실·공동육아나눔터·아이돌봄서비스)", dchips.count() >= 4 and all(k in dchip_txt for k in ["전체", "초등돌봄교실", "공동육아나눔터", "아이돌봄서비스"]), dchip_txt[:120])
        page.locator('.fbtn[data-kind="e"]').click()
        page.wait_for_timeout(450)
        rc_e = page.locator("#resultCount").inner_text().replace(",", "")
        check("돌봄 유형 필터 '초등돌봄교실'", int(rc_e) == 32, f"{dcount} → {rc_e}곳")
        page.locator("#list .ac-card .ac-main").first.click()
        page.wait_for_timeout(550)
        ddlg = page.locator("#detail").text_content() or ""
        check("돌봄 상세 모달(전화·주소·지도·운영시간·정원/인원)", page.evaluate("document.getElementById('detail').open") and all(k in ddlg for k in ["전화", "주소", "운영시간", "네이버", "카카오"]) and ("오후돌봄" in ddlg or "정원" in ddlg), page.locator("#dName").inner_text())
        check("돌봄 상세 모달 ★ 찜 버튼", page.locator("#dFav").is_visible() and "찜하기" in page.locator("#dFav").inner_text(), page.locator("#dFav").inner_text())
        shot(page, "34b-dolbom-mokpo-detail")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        page.click("#resetBtn")
        page.wait_for_timeout(350)
        page.select_option("#sort", "dist")
        page.wait_for_timeout(500)
        first_dd = page.locator("#list .ac-card .ac-top .ac-price").first.inner_text()
        check("돌봄 내 위치 가까운 순 정렬(목포)", ("m" in first_dd or "km" in first_dd), first_dd)
        ok, ov = overflow_ok(page)
        check("돌봄 지역 페이지 가로 오버플로 없음(데스크톱)", ok, ov)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        _p = ROOT / "screenshots" / "care-dolbom-desktop.png"
        page.screenshot(path=str(_p))
        report["shots"].append(str(_p))
        page.locator("#list .ac-card").nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        page.locator("#list .ac-card").nth(0).locator("[data-fav-toggle]").click()
        page.wait_for_timeout(350)
        d_cnt = page.locator(".top-pill[data-open-favs] [data-fav-count]").inner_text()
        check("돌봄 카드 ★ 찜 추가(dolbom)", page.locator("#list .ac-card").nth(0).locator("[data-fav-toggle]").inner_text() == "★ 찜됨" and d_cnt == "6", f"찜 합계 {d_cnt}")
        shot(page, "43a-dolbom-card-fav")

        # ---- /care-sports/ ----
        page.goto(base + "/care-sports/", wait_until="networkidle")
        page.wait_for_timeout(900)
        check("/care-sports/ 페이지", "체육" in page.locator("h1").inner_text())
        check("/care-sports/ 통계(체육시설 117,958곳)", "117,958" in page.locator(".quick-stats").inner_text().replace(" ", ""), page.locator(".quick-stats").inner_text().replace("\n", " ")[:100])
        shot(page, "34-care-index")
        page.goto(base + "/care-sports/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        page.wait_for_timeout(900)
        page.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        ccount = page.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 체육·돌봄 목록", int(ccount) > 100, f"{ccount}곳")
        page.locator('.schip[data-ftype="태권도"]').click()
        page.wait_for_timeout(450)
        rc_tk = page.locator("#resultCount").inner_text().replace(",", "")
        check("체육 종목 필터 '태권도'", 0 < int(rc_tk) < int(ccount), f"{ccount} → {rc_tk}곳")
        page.select_option("#sort", "dist")
        page.wait_for_timeout(450)
        first_dist = page.locator("#list .ac-card .ac-top .ac-price").first.inner_text()
        check("내 위치 가까운 순 정렬(목포)", ("m" in first_dist or "km" in first_dist), first_dist)
        align = page.evaluate("""() => { const c=document.querySelector('#list .ac-card'); const t=c.querySelector('.ac-top'); const p=c.querySelector('.ac-top .ac-price'); const b=c.querySelector('.ac-top .ac-badges'); if(!p||!b) return null; const cr=c.getBoundingClientRect(), pr=p.getBoundingClientRect(), tr=t.getBoundingClientRect(), br=b.getBoundingClientRect(); return {rightGap: Math.round(cr.right - pr.right), topGap: Math.round(pr.top - tr.top), rightOfBadges: Math.round(pr.left - br.right), shrink: getComputedStyle(p).flexShrink}; }""")
        check("거리 배지 카드 오른쪽 상단 고정(flex-shrink:0)", bool(align) and align["rightGap"] <= 22 and 0 <= align["topGap"] <= 6 and align["shrink"] == "0", align)
        shot(page, "35-care-mokpo-taekwondo")
        page.locator("#list .ac-card .ac-main").first.click()
        page.wait_for_timeout(550)
        cdlg = page.locator("#detail").text_content() or ""
        check("체육·돌봄 상세 모달", page.evaluate("document.getElementById('detail').open") and "시설유형" in cdlg and "네이버" in cdlg, page.locator("#dName").inner_text())
        check("체육·돌봄 상세 모달 ★ 찜 버튼", page.locator("#dFav").is_visible() and "찜하기" in page.locator("#dFav").inner_text(), page.locator("#dFav").inner_text())
        shot(page, "36-care-mokpo-detail")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        # ★ 찜 — 체육·돌봄 카드 ★ 찜
        ccards = page.locator("#list .ac-card")
        ccards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        ccards.nth(0).locator("[data-fav-toggle]").click()
        page.wait_for_timeout(300)
        c_cnt = page.locator(".top-pill[data-open-favs] [data-fav-count]").inner_text()
        check("체육·돌봄 카드 ★ 찜 추가", ccards.nth(0).locator("[data-fav-toggle]").inner_text() == "★ 찜됨" and c_cnt == "7", f"찜 합계 {c_cnt}")
        shot(page, "43-care-card-fav")
        page.click("#resetBtn")
        page.wait_for_timeout(250)

        # ---- ★ 찜 모달 (5탭 통합) ----
        page.locator(".top-pill[data-open-favs]").first.click()
        page.wait_for_timeout(450)
        f_items = page.locator("#favModal .favitem")
        fchips = page.locator("#favModal .fav-chip")
        chip_txts = [fchips.nth(i).inner_text().replace("\n", " ") for i in range(fchips.count())]
        f_txt = page.locator("#favModal").inner_text().replace("\n", " ")
        ftypes = " ".join(page.eval_on_selector_all("#favModal .favitem .ftype", "els => els.map(e => e.className)"))
        f_hrefs = page.eval_on_selector_all("#favModal .fav-acts a", "els => els.map(e => e.getAttribute('href')||'')")
        check("★ 찜 모달 5탭 통합 목록(7곳)", page.locator("#favModal").is_visible() and f_items.count() == 7 and "7곳" in page.locator("#favModalN").inner_text(), f"{f_items.count()}건 · {page.locator('#favModalN').inner_text()}")
        check("★ 찜 모달 6종 구분 배지", all(("ft-" + t) in ftypes for t in ["academy", "dolbom", "schools", "kids", "library", "care"]) and all(k in f_txt for k in ["학원", "돌봄·아동센터", "학교", "유치원", "도서관", "체육시설"]), ftypes)
        check("★ 찜 모달 구분 칩(전체·6종)", fchips.count() == 7 and any("학교 2" in c for c in chip_txts), chip_txts)
        check("★ 찜 모달 전화·지도·상세·빼기", any(h.startswith("tel:") for h in f_hrefs) and sum("map.naver.com" in h for h in f_hrefs) == 7 and sum("map.kakao.com" in h for h in f_hrefs) == 7 and page.locator("#favModal .fav-del").count() == 7, f"전화 {sum(h.startswith('tel:') for h in f_hrefs)} · 지도 {sum('map.naver.com' in h for h in f_hrefs)}")
        fav_keys = page.evaluate("Object.keys(JSON.parse(localStorage.getItem('aa_fav_v2')||'{}'))")
        check("localStorage type+id 키 분리", all(any(k.startswith(t + ":") for k in fav_keys) for t in ["academy", "dolbom", "schools", "kids", "library", "care"]), fav_keys)
        shot(page, "44-fav-modal-5tabs")
        page.locator('#favModal [data-fav-filter="kids"]').click()
        page.wait_for_timeout(300)
        check("★ 찜 모달 구분 칩 필터(유치원)", page.locator("#favModal .favitem").count() == 1 and page.locator("#favModal .favitem").first.get_attribute("data-ftype") == "kids", page.locator("#favModal .favitem").count())
        shot(page, "45-fav-modal-filter-kids")
        page.locator('#favModal [data-fav-filter="ALL"]').click()
        page.wait_for_timeout(250)
        s_href = page.locator('#favModal .favitem[data-ftype="schools"] .fav-name').first.get_attribute("href")
        check("★ 찜 다른 탭 상세 링크(학교 해시 딥링크)", "/schools/" in (s_href or "") and "#" in (s_href or ""), unq(s_href or ""))
        page.locator('#favModal .favitem[data-ftype="care"] .fav-name').click()
        page.wait_for_timeout(500)
        check("★ 찜 모달 상세 보기(같은 탭 모달 열림)", bool(page.evaluate("document.getElementById('detail').open")) and page.locator("#favModal").get_attribute("hidden") is not None and "체육" in (page.locator("#detail").text_content() or ""), page.locator("#dName").inner_text())
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        page.locator(".top-pill[data-open-favs]").first.click()
        page.wait_for_timeout(400)
        page.locator('#favModal .favitem[data-ftype="library"] [data-fav-remove]').click()
        page.wait_for_timeout(350)
        check("★ 찜 모달 빼기(도서관 제거 → 6곳)", page.locator("#favModal .favitem").count() == 6 and "6곳" in page.locator("#favModalN").inner_text() and page.locator('#favModal .favitem[data-ftype="library"]').count() == 0, page.locator("#favModalN").inner_text())
        want_school = page.locator('#favModal .favitem[data-ftype="schools"] .fav-name').first.inner_text()
        page.locator('#favModal .favitem[data-ftype="schools"] .fav-name').first.click()
        page.wait_for_load_state("networkidle")
        page.wait_for_function("() => { const d=document.getElementById('detail'); return d && d.open; }", timeout=8000)
        page.wait_for_timeout(250)
        check("★ 찜 다른 탭 상세 클릭 → 학교 페이지 이동·상세 열림", "/schools/" in page.url and "#" in page.url and page.locator("#dName").inner_text() == want_school, f"{unq(page.url)[-46:]} · {want_school}")
        check("★ 찜 다른 탭 상세 이동 후 찜 상태 유지", page.locator("#dFav").inner_text() == "★ 찜됨" and page.locator("#favModal").get_attribute("hidden") is not None, page.locator("#dFav").inner_text())
        shot(page, "46-schools-deeplink-from-fav")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        page.fill("#gs", "목포고")
        page.wait_for_timeout(650)
        h_refs = [unq(page.locator("#gsd a").nth(i).get_attribute("href")) for i in range(min(6, page.locator("#gsd a").count()))]
        check("헤더 통합 검색 '목포고' → /schools/ 링크(상세 모달 딥링크)", any("/schools/" in h and ("q=" in h or "#" in h) for h in h_refs), h_refs[:2])
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        ctx.close()

        # ======================= 🚸 안전·놀이터 (/safety/) — 데스크톱 1440 =======================
        sctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1,
                                   geolocation=MOKPO, permissions=["geolocation"], locale="ko-KR")
        sp = sctx.new_page()
        wire(sp)
        sp.goto(base + "/safety/", wait_until="networkidle")
        sp.wait_for_timeout(900)
        check("/safety/ 안전·놀이터 페이지", "어린이보호구역" in sp.locator("h1").inner_text(), sp.locator("h1").inner_text().replace("\n", " ")[:60])
        sq = sp.locator(".quick-stats").inner_text().replace("\n", " ")
        check("/safety/ 통계(스쿨존 14,162곳 · CCTV 11,369곳 · 31,171대 · 놀이시설 85,547곳)", all(k in sq.replace(" ", "") for k in ["14,162", "11,369", "31,171", "85,547", "499"]), sq[:200])
        check("/safety/ 시·도별 스쿨존·CCTV·놀이시설 현황 표 17개 시·도", sp.locator(".sztbl tbody tr").count() >= 17 and "놀이시설" in sp.locator(".sztbl thead").inner_text() and "23,624" in sp.locator(".sztbl tbody tr", has_text="경기도").first.inner_text() and "10,958" in sp.locator(".sztbl tbody tr", has_text="서울특별시").first.inner_text(), sp.locator(".sztbl tbody tr").count())
        check("/safety/ 히어로 어린이놀이시설 안내", "어린이놀이시설" in sp.locator(".tab-hero").inner_text() and "85,547" in sp.locator(".tab-hero").inner_text(), sp.locator(".tab-hero").inner_text().replace("\n", " ")[:120])
        shot(sp, "51-safety-index")
        sp.goto(base + "/safety/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        sp.wait_for_timeout(900)
        wait_cards(sp)
        scount = sp.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 안전시설 목록(스쿨존 96 + 놀이시설 423 = 519곳)", int(scount) == 519, f"{scount}곳")
        schips = sp.locator(".fbtn[data-kind]")
        schip_txt = " ".join(schips.nth(i).inner_text().replace("\n", " ") for i in range(schips.count()))
        check("시설종류 칩(전체·초등학교·유치원·어린이집·놀이시설)", schips.count() >= 5 and all(k in schip_txt for k in ["전체", "초등학교", "유치원", "어린이집", "놀이시설"]), schip_txt[:160])
        sp.locator('.fbtn[data-kind="유치원"]').click()
        sp.wait_for_timeout(400)
        rc_k = sp.locator("#resultCount").inner_text().replace(",", "")
        check("스쿨존 시설종류 필터 '유치원'", int(rc_k) == 43, f"{scount} → {rc_k}곳")
        sp.locator("#cctvOnly").check()
        sp.wait_for_timeout(400)
        rc_c = sp.locator("#resultCount").inner_text().replace(",", "")
        check("스쿨존 'CCTV 설치 구역만' 필터", 0 < int(rc_c) < int(rc_k), f"{rc_k} → {rc_c}곳")
        # ---- 2026-12-25: 어린이놀이시설(15124519) 하위 필터·상세 ----
        sp.locator('.fbtn[data-kind="놀이시설"]').click()
        sp.wait_for_timeout(450)
        rc_p = sp.locator("#resultCount").inner_text().replace(",", "")
        check("목포시 어린이놀이시설 칩(423곳)", rc_p == "423" and sp.locator("#playFilters").is_visible() and sp.locator("#playOper").is_visible(), f"{rc_c} → {rc_p}곳")
        check("놀이시설 선택 시 CCTV 필터 숨김", not sp.locator("#cctvWrap").is_visible(), sp.locator("#cctvWrap").is_visible())
        sp.locator('.pbtn[data-place="주택단지"]').click()
        sp.wait_for_timeout(400)
        rc_pl = sp.locator("#resultCount").inner_text().replace(",", "")
        check("놀이시설 설치장소 필터 '주택단지'(240곳)", rc_pl == "240", f"{rc_p} → {rc_pl}곳")
        sp.locator('.obtn[data-oper="이용금지"]').click()
        sp.wait_for_timeout(400)
        rc_op = sp.locator("#resultCount").inner_text().replace(",", "")
        check("놀이시설 운영상태 필터 '이용금지'(주택단지 1곳)", rc_op == "1", f"{rc_pl} → {rc_op}곳")
        sp.locator('.obtn[data-oper="운영"]').click()
        sp.wait_for_timeout(400)
        rc_op2 = sp.locator("#resultCount").inner_text().replace(",", "")
        check("놀이시설 운영상태 필터 '운영'(주택단지 239곳)", rc_op2 == "239", f"{rc_op2}곳")
        sp.click("#resetBtn")
        sp.wait_for_timeout(300)
        sp.locator('.fbtn[data-kind="놀이시설"]').click()
        sp.wait_for_timeout(450)
        sp.locator("#q").fill("주택단지")
        sp.wait_for_timeout(450)
        rc_q = sp.locator("#resultCount").inner_text().replace(",", "")
        check("놀이시설 검색어 '주택단지'(240곳)", rc_q == "240", f"{rc_q}곳")
        sp.click("#resetBtn")
        sp.wait_for_timeout(300)
        sp.locator('.fbtn[data-kind="놀이시설"]').click()
        sp.wait_for_timeout(450)
        _pp = ROOT / "screenshots" / "safety-playground-desktop.png"
        sp.screenshot(path=str(_pp))
        report["shots"].append(str(_pp))
        sp.locator("#list .ac-card .ac-main").first.click()
        sp.wait_for_timeout(550)
        pdlg = sp.locator("#detail").text_content() or ""
        check("놀이시설 상세 모달(설치장소·설치일·운영 상태·좌표)", sp.evaluate("document.getElementById('detail').open") and all(k in pdlg for k in ["어린이놀이시설", "설치장소", "설치일", "운영 상태", "위도·경도", "네이버", "카카오"]), sp.locator("#dName").inner_text())
        shot(sp, "51b-safety-playground-modal")
        sp.keyboard.press("Escape")
        sp.wait_for_timeout(250)
        sp.click("#resetBtn")
        sp.wait_for_timeout(300)
        sp.locator('.fbtn[data-kind="초등학교"]').click()
        sp.wait_for_timeout(400)
        sp.locator("#list .ac-card .ac-main").first.click()
        sp.wait_for_timeout(550)
        sdlg = sp.locator("#detail").text_content() or ""
        check("스쿨존 상세 모달(CCTV·관할경찰서·도로폭·좌표)", sp.evaluate("document.getElementById('detail').open") and all(k in sdlg for k in ["관할경찰서", "CCTV 설치", "보호구역 도로폭", "위도·경도", "네이버", "카카오"]), sp.locator("#dName").inner_text())
        check("스쿨존 상세 모달 ★ 찜 버튼", sp.locator("#dFav").is_visible() and "찜하기" in sp.locator("#dFav").inner_text(), sp.locator("#dFav").inner_text())
        sp.keyboard.press("Escape")
        sp.wait_for_timeout(250)
        sp.click("#resetBtn")
        sp.wait_for_timeout(300)
        sp.select_option("#sort", "dist")
        sp.wait_for_timeout(500)
        first_sd = sp.locator("#list .ac-card .ac-top .ac-price").first.inner_text()
        check("스쿨존 내 위치 가까운 순 정렬(목포)", ("m" in first_sd or "km" in first_sd), first_sd)
        ok, ov = overflow_ok(sp)
        check("안전·놀이터 페이지 가로 오버플로 없음(데스크톱)", ok, ov)
        sp.evaluate("window.scrollTo(0, 0)")
        sp.wait_for_timeout(250)
        _sp = ROOT / "screenshots" / "safety-schoolzone-desktop.png"
        sp.screenshot(path=str(_sp))
        report["shots"].append(str(_sp))
        # 학교 탭 카드 🚸 배지·상세 안전 정보
        sp.goto(base + "/schools/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        sp.wait_for_timeout(900)
        wait_cards(sp)
        sbadges = sp.locator("#list .ac-card .badge.sz")
        check("학교 카드 🚸 어린이보호구역 · CCTV 배지", sbadges.count() >= 5 and "🚸 어린이보호구역" in sbadges.first.inner_text() and "CCTV" in sbadges.first.inner_text(), f"{sbadges.count()}개 · {sbadges.first.inner_text() if sbadges.count() else ''}")
        sp.evaluate("() => { const c=[...document.querySelectorAll('#list .ac-card')].find(x=>x.querySelector('.badge.sz')); if(c) c.querySelector('.ac-main').click(); }")
        sp.wait_for_timeout(550)
        sdlg2 = sp.locator("#detail").text_content() or ""
        check("학교 상세 모달 🚸 안전 정보(관할경찰서·도로폭·좌표)", sp.evaluate("document.getElementById('detail').open") and "어린이보호구역" in sdlg2 and "관할경찰서" in sdlg2 and "도로폭" in sdlg2 and "좌표" in sdlg2, sp.locator("#dName").inner_text())
        shot(sp, "52-schools-safety-modal")
        sp.keyboard.press("Escape")
        sp.wait_for_timeout(200)
        sp.goto(base + "/kids/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        sp.wait_for_timeout(900)
        wait_cards(sp)
        kbadges = sp.locator("#list .ac-card .badge.sz")
        check("유치원 카드 🚸 어린이보호구역 · CCTV 배지", kbadges.count() >= 5 and "🚸 어린이보호구역" in kbadges.first.inner_text(), f"{kbadges.count()}개")
        sp.evaluate("() => { const c=[...document.querySelectorAll('#list .ac-card')].find(x=>x.querySelector('.badge.sz')); if(c) c.querySelector('.ac-main').click(); }")
        sp.wait_for_timeout(550)
        kdlg2 = sp.locator("#detail").text_content() or ""
        check("유치원 상세 모달 🚸 안전 정보", sp.evaluate("document.getElementById('detail').open") and "어린이보호구역" in kdlg2 and "관할경찰서" in kdlg2, sp.locator("#dName").inner_text())
        sp.keyboard.press("Escape")
        sp.wait_for_timeout(200)
        sp.locator('.ptabs a[href="/safety/"]').first.click()
        sp.wait_for_load_state("networkidle")
        sp.wait_for_timeout(500)
        check("상단 탭 🚸 안전·놀이터 이동", "/safety/" in sp.url and "어린이보호구역" in sp.locator("h1").inner_text(), sp.url[-40:])
        # 모든 탭 페이지 유형 전수: 기본 select 0개(전부 apick-native 로 숨김 + 버튼) · 옵션 수 · 모달 열림
        cover_bad = []
        for path, nopt, lab in [("/region/", 4, "학원"), ("/schools/", 3, "학교"), ("/kids/", 5, "유치원"), ("/library/", 4, "도서관"),
                                ("/care/", 2, "돌봄"), ("/care-sports/", 2, "체육·돌봄"), ("/safety/", 3, "안전")]:
            sp.goto(base + path + q("전라남도-목포시") + ".html", wait_until="networkidle")
            sp.wait_for_timeout(800 if path != "/region/" else 600)
            cvx = picker_cover(sp)
            if not (cvx["select"] == cvx["btn"] == 1 and cvx["bad"] == 0):
                cover_bad.append((lab, cvx))
                continue
            sp.locator(".apick-btn").first.click()
            sp.wait_for_timeout(320)
            ix = sheet_info(sp)
            sp.keyboard.press("Escape")
            sp.wait_for_timeout(180)
            if not (ix and ix["vis"] and ix["items"] == nopt and ix["title"] == "정렬 방식 고르기" and not sp.locator("#apickSheet").is_visible()):
                cover_bad.append((lab, "sheet", ix))
        check("7개 페이지 유형 전수: 기본 select 0개 · 정렬 모달 옵션 수 일치", not cover_bad, cover_bad[:4])
        sctx.close()

        # ======================= 정적 페이지·자산·매니페스트 =======================
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
        p2 = ctx2.new_page()
        wire(p2)
        for path in ["/about.html", "/privacy.html", "/404.html"]:
            resp = p2.goto(base + path, wait_until="domcontentloaded")
            check(f"정적 페이지 {path}", resp is not None and resp.status == 200, resp.status if resp else "no resp")
            t = p2.title()
            check(f"{path} 브랜드·타이틀", BRAND in t and BRAND in p2.locator("body").inner_text(), t)
        p2.goto(base + "/about.html", wait_until="networkidle")
        atxt = p2.locator("body").inner_text()
        check("about 기능 안내", all(k in atxt for k in ["내 위치 기준", "분야별 교습비 시세", "학원 나란히 비교", "상담 메모"]))
        shot(p2, "11-about-desktop")
        p2.goto(base + "/privacy.html", wait_until="networkidle")
        check("privacy localStorage 안내", "localStorage" in p2.locator("body").inner_text())
        for path in ["/sitemap.xml", "/robots.txt"]:
            resp = p2.goto(base + path, wait_until="domcontentloaded")
            check(f"정적 파일 {path}", resp is not None and resp.status == 200, resp.status if resp else "no resp")
        p2.goto(base + "/robots.txt", wait_until="domcontentloaded")
        check("robots.txt sitemap", "Sitemap:" in p2.locator("body").inner_text())

        req = ctx2.request
        r_man = req.get(base + "/manifest.webmanifest")
        man = r_man.json() if r_man.ok else {}
        check("manifest name/short_name", man.get("name") == MANIFEST_NAME and man.get("short_name") == BRAND_SHORT, f"{man.get('name')} / {man.get('short_name')}")
        check("manifest 아이콘 4종", len(man.get("icons") or []) == 4 and man.get("theme_color") == "#1D4ED8")
        icon_ok = True
        for f in ["icon-192.png", "icon-512.png", "icon-maskable-192.png", "icon-maskable-512.png", "apple-touch-icon.png",
                  "favicon.ico", "favicon-16x16.png", "favicon-32x32.png", "icon.svg", "og-card.png", "og-card.webp", "brand/jeonnampost-h.png"]:
            rr = req.get(base + "/" + f)
            if rr.status != 200:
                icon_ok = False
        check("아이콘·OG·본지 로고 200", icon_ok)
        r_idx = req.get(base + "/data/search_index.json")
        idx_json = r_idx.json() if r_idx.ok else {}
        idx_size = len(r_idx.body()) if r_idx.ok else 0
        check("search_index.json 구조", len(idx_json.get("regions") or []) == 233 and len(idx_json.get("keywords") or []) >= 30 and len(idx_json.get("dongs") or []) >= 2000 and idx_size < 600000,
              f"regions {len(idx_json.get('regions') or [])} · keywords {len(idx_json.get('keywords') or [])} · dongs {len(idx_json.get('dongs') or [])} · {idx_size/1024:.0f}KB")
        r_geo = req.get(base + "/data/regions_geo.json")
        geo_json = r_geo.json() if r_geo.ok else {}
        check("regions_geo.json 233개", geo_json.get("count") == 233 and len(geo_json.get("regions") or []) == 233)
        # 옛 브랜드 잔존 확인
        leftover = []
        for path in ["/", "/about.html", "/privacy.html", "/404.html", "/manifest.webmanifest", "/region/" + q("전라남도-목포시") + ".html"]:
            rt = req.get(base + path).text()
            if "ACADEMY ARCHIVE" in rt.upper().replace("ACADEMYARCHIVE", "ACADEMY ARCHIVE") or "Academy Archive" in rt:
                leftover.append(path)
        check("옛 영문 브랜드 잔존 0", len(leftover) == 0, leftover)
        ctx2.close()

        # ======================= 위치 미허용 컨텍스트 =======================
        ngctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
        ngp = ngctx.new_page()
        wire(ngp)
        ngp.goto(base + "/", wait_until="networkidle")
        ngp.wait_for_timeout(700)
        ng_txt = ngp.locator("[data-locbar]").first.inner_text().replace("\n", " ")
        check("위치 미허용: '내 위치 기준' 버튼 표시", "내 위치 기준" in ng_txt and "현재 위치 기준" not in ng_txt, ng_txt[:60])
        ngp.fill("#q", "수학")
        ngp.wait_for_timeout(500)
        ng_first = ngp.locator("#qd a").first.inner_text().replace("\n", " ") if ngp.locator("#qd a").count() else ""
        check("위치 없음: 전국 기준 '수학' 결과", ngp.locator("#qd a").count() > 0 and "수학" in ng_first and "목포시 · 수학" not in ng_first, ng_first[:70])
        ngp.screenshot(path=str(out_dir / f"{tag}-12-home-nolocation.png"))
        report["shots"].append(str(out_dir / f"{tag}-12-home-nolocation.png"))
        ngctx.close()

        # ======================= 모바일 390 =======================
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                   geolocation=MOKPO, permissions=["geolocation"], locale="ko-KR")
        mp = mctx.new_page()
        wire(mp)
        mp.goto(base + "/", wait_until="networkidle")
        mp.wait_for_timeout(1500)
        mnav = mp.locator(".mnav")
        mnav_labels = [mnav.locator("a").nth(i).inner_text().replace("\n", " ") for i in range(mnav.locator("a").count())]
        check("모바일 하단 6탭 내비게이션", mnav.is_visible() and mnav.locator("a").count() == 6 and all(k in " ".join(mnav_labels) for k in ["학원", "돌봄", "학교", "유치원", "도서관", "안전"]), mnav_labels)
        ok, ov = overflow_ok(mp)
        check("모바일 홈 가로 오버플로 없음", ok, ov)
        msb = mp.eval_on_selector("#q", "e => e.getBoundingClientRect().height")
        check("모바일 검색창 48px 이상", msb >= 48, f"{msb:.0f}px")
        shot(mp, "13-home-mobile")
        mp.fill("#q", "수학")
        mp.wait_for_timeout(500)
        shot(mp, "14-home-mobile-search")
        mp.locator("#qd a").first.click()
        mp.wait_for_load_state("networkidle")
        wait_cards(mp)
        mp.wait_for_timeout(500)
        check("모바일 검색 → 목포시 ?q=수학", "목포시" in mp.locator("h1").inner_text() and mp.input_value("#q") == "수학", mp.locator("#resultCount").inner_text())
        ok, ov = overflow_ok(mp)
        check("모바일 지역 페이지 가로 오버플로 없음", ok, ov)
        # 2026-12-24: 모바일 390px — '과목별 평균 대비 교습비' 제목·'세로선 = 전국 평균' 배지·분류 라벨이 한 줄(줄바꿈 없음)
        mwc = mp.evaluate("""() => { const tag = document.querySelector('.subjchart-tag'); const ti = document.querySelector('.subjchart-title');
          const labs = Array.from(document.querySelectorAll('.chartcard .chart-lab')).map(e => { const lh = parseFloat(getComputedStyle(e).lineHeight) || 16; return {t: e.innerText.replace(/\\n/g, ' '), h: Math.round(e.getBoundingClientRect().height), lh: Math.round(lh), one: e.getBoundingClientRect().height <= lh * 1.6}; });
          return {tag: !!tag && getComputedStyle(tag).whiteSpace === 'nowrap' && tag.getBoundingClientRect().height <= 24,
                  title: !!ti && getComputedStyle(ti).whiteSpace === 'nowrap' && ti.getBoundingClientRect().height <= 26,
                  labs: labs.length, labsOk: labs.length >= 6 && labs.every(x => x.one)}; }""")
        check("모바일 390 교습비 차트 라벨 한 줄(줄바꿈 없음)", mwc["tag"] and mwc["title"] and mwc["labsOk"], mwc)
        mp.screenshot(path=str(out_dir / f"{tag}-15-mokpo-mobile-top.png"))
        report["shots"].append(str(out_dir / f"{tag}-15-mokpo-mobile-top.png"))
        mp.fill("#q", "")
        mp.wait_for_timeout(450)
        # 차트·컨트롤 화면
        mp.locator(".chartcard").scroll_into_view_if_needed()
        mp.wait_for_timeout(200)
        shot(mp, "16-mokpo-mobile-chart")
        mp.locator(".controls").scroll_into_view_if_needed()
        mp.wait_for_timeout(200)
        shot(mp, "17-mokpo-mobile-controls")
        # 모바일 커스텀 정렬 바텀시트(390) — 버튼 → 흰색 바텀시트 하단 밀착 → 선택 → 반영·닫힘
        mcv = picker_cover(mp)
        check("모바일 학원: 네이티브 select 숨김 + 커스텀 버튼", mcv["select"] == 1 and mcv["btn"] == 1 and mcv["bad"] == 0, mcv)
        mobile_sheet(mp, "학원", 4, "61-mobile-sheet-academy", expect_on="교습비 낮은순")
        mp.locator("#apickSheet .apick-item", has_text="교습비 높은순").first.click()
        mp.wait_for_timeout(500)
        mph = mp.evaluate("""() => ({open: !document.getElementById('apickSheet').hidden, val: document.getElementById('sort').value, btn: document.querySelector('.apick-btn').innerText.replace(/\\n/g,' '), body: document.body.className, first: (document.querySelector('#list .ac-card .ac-price')||{}).textContent||''})""")
        check("모바일 바텀시트 '교습비 높은순' 선택 → 반영·닫힘", (not mph["open"]) and mph["val"] == "price_desc" and "교습비 높은순" in mph["btn"] and "modal-open" not in mph["body"] and "원" in mph["first"], mph)
        mp.select_option("#sort", "price_asc")
        mp.wait_for_timeout(400)
        # 모바일 하단 5탭 → 학교 탭 이동 확인 후 복귀
        mp.locator('.mnav a[href="/schools/"]').click()
        mp.wait_for_load_state("networkidle")
        mp.wait_for_timeout(500)
        check("모바일 하단 5탭 → /schools/ 이동", "/schools/" in mp.url and "학교" in mp.locator("h1").inner_text(), mp.url[-40:])
        mp.go_back()
        mp.wait_for_load_state("networkidle")
        wait_cards(mp)
        mp.wait_for_timeout(500)
        # 비교함 (모바일)
        mcards = mp.locator("#list .ac-card")
        # 목록 중앙으로 스크롤해 카드 버튼 클릭 (고정 헤더·하단 탭에 가리지 않게)
        mcards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        mp.wait_for_timeout(200)
        mcards.nth(0).locator("[data-cmp-toggle]").click()
        mp.wait_for_timeout(250)
        mcards.nth(1).evaluate("e => e.scrollIntoView({block:'center'})")
        mcards.nth(1).locator("[data-cmp-toggle]").click()
        mp.wait_for_timeout(300)
        check("모바일 비교함 하단 바", mp.locator("#cmpTray").is_visible() and mp.locator("#ctrayN").inner_text() == "2")
        mnav_after = mp.locator(".mnav").is_visible()
        ok, ov = overflow_ok(mp)
        check("모바일 비교함 표시 시 6탭 숨김·오버플로 없음", (not mnav_after) and ok, f"mnav {mnav_after} · {ov}")
        shot(mp, "18-mokpo-mobile-compare-tray")
        mp.locator("#ctrayGo").click()
        mp.wait_for_timeout(400)
        check("모바일 비교 모달", mp.locator("#cmpModal").is_visible() and mp.locator("#cmpModal .cmpcol").count() == 2)
        shot(mp, "19-mokpo-mobile-compare-modal")
        mp.locator("#cmpModal .cmodal-x").click()
        mp.wait_for_timeout(250)
        mp.locator("#ctrayClear").click()
        mp.wait_for_timeout(250)
        check("모바일 비교함 비우기 → 6탭 복귀", (not mp.locator("#cmpTray").is_visible()) and mp.locator(".mnav").is_visible())
        # 찜 (모바일) — 상세 모달에서 찜 + 메모
        mcards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        mp.wait_for_timeout(200)
        mcards.nth(0).locator(".ac-main").click()
        mp.wait_for_timeout(500)
        check("모바일 상세 모달", mp.evaluate("document.getElementById('detail').open"))
        shot(mp, "20-mokpo-mobile-detail-top")
        mp.click("#dFav")
        mp.wait_for_timeout(200)
        mp.fill("#dNote", "모바일 메모: 레벨테스트 12/27 4시")
        mp.wait_for_timeout(200)
        mp.evaluate("document.querySelector('#detail .dlg-inner').scrollTop = document.querySelector('#detail .dlg-inner').scrollHeight")
        mp.wait_for_timeout(300)
        shot(mp, "21-mokpo-mobile-detail-bottom")
        mp.click("#dClose")
        mp.wait_for_timeout(250)
        mp.locator(".top-pill[data-open-favs]").first.click()
        mp.wait_for_timeout(400)
        mfav_items = mp.locator("#favModal .favitem").count()
        mfav_note = mp.locator("#favModal .fav-note").first.input_value() if mfav_items else ""
        check("모바일 찜 모달 (학원·메모 표시)", mp.locator("#favModal").is_visible() and mfav_items == 1 and "모바일 메모" in mfav_note, f"{mfav_items}개")
        shot(mp, "22-mokpo-mobile-fav-modal")
        mp.locator("#favModal .cmodal-x").click()
        mp.wait_for_timeout(200)
        # 목록 중앙으로 스크롤해 카드 계층 스크린샷
        mcards.nth(0).evaluate("e => e.scrollIntoView({block:'center'})")
        mp.wait_for_timeout(200)
        shot(mp, "23-mokpo-mobile-cards")
        # AInstant 즉시 목록(학교 허브)에 주입된 select 도 커스텀 피커로 자동 교체되는지
        mp.goto(base + "/schools/", wait_until="networkidle")
        mp.wait_for_timeout(1500)
        try:
            mp.wait_for_selector("#instantList .apick-btn", timeout=10000)
        except Exception:
            pass
        inst_ok = mp.evaluate("""() => { const s=document.querySelector('#instantList select'); const b=document.querySelector('#instantList .apick-btn'); if(!s||!b) return null; const c=getComputedStyle(s); return {cls:s.className, w:c.width, op:c.opacity, pe:c.pointerEvents, val:s.value, btn:b.innerText.replace(/\\n/g,' ')}; }""")
        check("허브 즉시 목록(AInstant)에 주입된 select → 커스텀 피커 자동 교체", bool(inst_ok) and "apick-native" in inst_ok["cls"] and inst_ok["w"] == "1px" and inst_ok["op"] == "0" and inst_ok["pe"] == "none" and "이름순" in inst_ok["btn"], inst_ok)
        if inst_ok:
            mobile_sheet(mp, "학교 허브 즉시 목록", 3, "62-mobile-sheet-schools-instant", expect_on="이름순")
            mp.locator("#apickSheet .apick-item", has_text="오늘 급식 있는 학교 먼저").first.click()
            mp.wait_for_timeout(500)
            hi = mp.evaluate("""() => { const s=document.querySelector('#instantList select'); const b=document.querySelector('#instantList .apick-btn'); return {open: !document.getElementById('apickSheet').hidden, val: s.value, btn: b.innerText.replace(/\\n/g,' ')}; }""")
            check("허브 즉시 목록 바텀시트 '오늘 급식 있는 학교 먼저' → 즉시 목록 정렬 반영", (not hi["open"]) and hi["val"] == "meal" and "급식" in hi["btn"], hi)
        # 모바일: 학교 카드 찜 추가 → 헤더 합계 2 · 찜 모달 2종
        mp.goto(base + "/schools/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        mp.wait_for_timeout(900)
        mp.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        mobile_sheet(mp, "학교", 3, "63-mobile-sheet-schools", expect_on="이름순")
        mp.locator("#apickSheet .apick-item", has_text="학사일정 많은 순").first.click()
        mp.wait_for_timeout(450)
        sch_i = mp.evaluate("() => ({open: !document.getElementById('apickSheet').hidden, val: document.getElementById('sort').value, btn: document.querySelector('.apick-btn').innerText.replace(/\\n/g,' ')})")
        check("모바일 학교 바텀시트 '학사일정 많은 순' 선택 → 반영·닫힘", (not sch_i["open"]) and sch_i["val"] == "sched" and "학사일정" in sch_i["btn"], sch_i)
        mp.select_option("#sort", "name")
        mp.wait_for_timeout(300)
        mp.locator("#algToggle").click()
        mp.wait_for_timeout(250)
        check("모바일 알레르기 체크 패널", mp.locator("#algPanel").is_visible() and mp.locator("#algChips .alg-chip").count() == 19, mp.locator("#algChips .alg-chip").count())
        ok, ov = overflow_ok(mp)
        check("모바일 알레르기 패널 가로 오버플로 없음", ok, ov)
        shot(mp, "48a-mobile-allergy")
        mp.locator("#algToggle").click()
        mp.wait_for_timeout(150)
        msc = mp.locator("#list .ac-card").first
        msc.evaluate("e => e.scrollIntoView({block:'center'})")
        mp.wait_for_timeout(200)
        msc.locator("[data-fav-toggle]").click()
        mp.wait_for_timeout(300)
        m_sum = mp.locator(".top-pill[data-open-favs] [data-fav-count]").inner_text()
        check("모바일 헤더 ★ 찜 카운트 전체 합계", m_sum == "2" and msc.locator("[data-fav-toggle]").inner_text() == "★ 찜됨", f"합계 {m_sum}")
        shot(mp, "48-mobile-schools-card-fav")
        mp.locator(".top-pill[data-open-favs]").first.click()
        mp.wait_for_timeout(400)
        check("모바일 찜 모달 2종(학원+학교)", mp.locator("#favModal .favitem").count() == 2 and mp.locator('#favModal .favitem[data-ftype="schools"]').count() == 1 and mp.locator('#favModal .favitem[data-ftype="academy"]').count() == 1, mp.locator("#favModalN").inner_text())
        ok, ov = overflow_ok(mp)
        check("모바일 찜 모달 가로 오버플로 없음", ok, ov)
        shot(mp, "49-mobile-fav-modal-2tabs")
        mp.locator("#favModal .cmodal-x").click()
        mp.wait_for_timeout(200)
        # 모바일 돌봄·아동센터(/care/) — 유형 칩·정렬·상세 모달·오버플로 0 + 스크린샷
        mp.goto(base + "/care/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        mp.wait_for_timeout(900)
        mp.wait_for_function("() => document.querySelectorAll('#list .ac-card').length > 0 && getComputedStyle(document.getElementById('skeleton')).display === 'none'", timeout=15000)
        ok, ov = overflow_ok(mp)
        check("모바일 돌봄·아동센터 가로 오버플로 없음", ok, ov)
        check("모바일 돌봄 하단 6탭 표시(돌봄 활성)", mp.locator(".mnav").is_visible() and "on" in (mp.locator('.mnav a[href="/care/"]').get_attribute("class") or ""))
        mchips = mp.locator(".fbtn")
        check("모바일 돌봄 유형 칩 표시", mchips.count() >= 4 and mp.locator('.fbtn[data-kind="e"]').is_visible(), mchips.count())
        mp.evaluate("window.scrollTo(0, 0)")
        mp.wait_for_timeout(250)
        _pm = ROOT / "screenshots" / "care-dolbom-mobile.png"
        mp.screenshot(path=str(_pm))
        report["shots"].append(str(_pm))
        mp.locator('.fbtn[data-kind="e"]').click()
        mp.wait_for_timeout(450)
        mrc_e = mp.locator("#resultCount").inner_text().replace(",", "")
        check("모바일 돌봄 유형 필터 '초등돌봄교실'", int(mrc_e) == 32, f"{mrc_e}곳")
        mp.locator("#list .ac-card .ac-main").first.click()
        mp.wait_for_timeout(500)
        check("모바일 돌봄 상세 모달", mp.evaluate("document.getElementById('detail').open") and mp.locator("#dFav").is_visible() and "주소" in (mp.locator("#detail").text_content() or ""))
        shot(mp, "50-mobile-dolbom-detail")
        mp.click("#dClose")
        mp.wait_for_timeout(200)
        ok, ov = overflow_ok(mp)
        check("모바일 돌봄 상세 닫은 뒤 오버플로 없음", ok, ov)
        mobile_sheet(mp, "돌봄·아동센터", 2, "64-mobile-sheet-care", expect_on="이름순")
        mp.keyboard.press("Escape")
        mp.wait_for_timeout(180)
        # 모바일 🚸 안전·놀이터(/safety/) — 390px
        mp.goto(base + "/safety/" + q("전라남도-목포시") + ".html", wait_until="networkidle")
        mp.wait_for_timeout(900)
        wait_cards(mp)
        ok, ov = overflow_ok(mp)
        check("모바일 안전·놀이터 가로 오버플로 없음", ok, ov)
        check("모바일 안전·놀이터 하단 6탭 표시(안전 활성)", mp.locator(".mnav").is_visible() and mp.locator(".mnav a").count() == 6 and "on" in (mp.locator('.mnav a[href="/safety/"]').get_attribute("class") or ""))
        mp.evaluate("window.scrollTo(0, 0)")
        mp.wait_for_timeout(250)
        _pm2 = ROOT / "screenshots" / "safety-schoolzone-mobile.png"
        mp.screenshot(path=str(_pm2))
        report["shots"].append(str(_pm2))
        mp.locator('.fbtn[data-kind="초등학교"]').click()
        mp.wait_for_timeout(450)
        check("모바일 스쿨존 카드 CCTV 배지", mp.locator("#list .ac-card .badge.sz").count() >= 2 and "CCTV" in mp.locator("#list .ac-card .badge.sz").first.inner_text(), mp.locator("#list .ac-card .badge.sz").count())
        mp.locator("#list .ac-card .ac-main").first.click()
        mp.wait_for_timeout(500)
        check("모바일 스쿨존 상세 모달", mp.evaluate("document.getElementById('detail').open") and "CCTV" in (mp.locator("#detail").text_content() or ""))
        shot(mp, "53-mobile-safety-detail")
        mp.click("#dClose")
        mp.wait_for_timeout(200)
        # 모바일 어린이놀이시설 목록·상세(390px)
        mp.click("#resetBtn")
        mp.wait_for_timeout(300)
        mp.locator('.fbtn[data-kind="놀이시설"]').click()
        mp.wait_for_timeout(500)
        check("모바일 놀이시설 칩(423곳)·설치장소 칩 표시", mp.locator("#resultCount").inner_text().replace(",", "") == "423" and mp.locator("#playFilters").is_visible() and mp.locator(".pbtn").count() >= 4, mp.locator(".pbtn").count())
        ok, ov = overflow_ok(mp)
        check("모바일 놀이시설 필터 펼친 뒤 가로 오버플로 없음", ok, ov)
        mp.evaluate("window.scrollTo(0, 0)")
        mp.wait_for_timeout(250)
        _pm3 = ROOT / "screenshots" / "safety-playground-mobile.png"
        mp.screenshot(path=str(_pm3))
        report["shots"].append(str(_pm3))
        mp.locator("#list .ac-card .ac-main").first.click()
        mp.wait_for_timeout(500)
        mpdlg = mp.locator("#detail").text_content() or ""
        check("모바일 놀이시설 상세 모달(설치장소·설치일·운영 상태)", mp.evaluate("document.getElementById('detail').open") and all(k in mpdlg for k in ["어린이놀이시설", "설치장소", "설치일", "운영 상태"]), mp.locator("#dName").inner_text())
        shot(mp, "54-mobile-safety-playground-detail")
        mp.click("#dClose")
        mp.wait_for_timeout(200)
        ok, ov = overflow_ok(mp)
        check("모바일 놀이시설 상세 닫은 뒤 오버플로 없음", ok, ov)
        mp.click("#resetBtn")
        mp.wait_for_timeout(300)
        ok, ov = overflow_ok(mp)
        check("모바일 안전·놀이터 상세 닫은 뒤 오버플로 없음", ok, ov)
        mobile_sheet(mp, "안전·놀이터", 3, "65-mobile-sheet-safety", expect_on="이름순")
        mp.locator("#apickSheet .apick-item", has_text="CCTV 많은 순").first.click()
        mp.wait_for_timeout(450)
        sh_i = mp.evaluate("() => ({open: !document.getElementById('apickSheet').hidden, val: document.getElementById('sort').value, btn: document.querySelector('.apick-btn').innerText.replace(/\\n/g,' ')})")
        check("모바일 안전 바텀시트 'CCTV 많은 순' 선택 → 반영·닫힘", (not sh_i["open"]) and sh_i["val"] == "cctv" and "CCTV" in sh_i["btn"], sh_i)
        # 모바일 유치원·도서관 — 정렬 바텀시트(390) + '내 위치 가까운 순' 선택
        for tpath, tlabel, tn, tshot in [("/kids/", "유치원", 5, "66-mobile-sheet-kids"), ("/library/", "도서관", 4, "67-mobile-sheet-library")]:
            mp.goto(base + tpath + q("전라남도-목포시") + ".html", wait_until="networkidle")
            mp.wait_for_timeout(900)
            wait_cards(mp)
            mobile_sheet(mp, tlabel, tn, tshot, expect_on="이름순")
            mp.locator("#apickSheet .apick-item", has_text="내 위치 가까운 순").first.click()
            mp.wait_for_timeout(500)
            ki = mp.evaluate("() => ({open: !document.getElementById('apickSheet').hidden, val: document.getElementById('sort').value, btn: document.querySelector('.apick-btn').innerText.replace(/\\n/g,' ')})")
            check(f"모바일 {tlabel} 바텀시트 '📍 내 위치 가까운 순' 선택 → 거리순 반영", (not ki["open"]) and ki["val"] == "dist" and "가까운 순" in ki["btn"], ki)
            ok, ov = overflow_ok(mp)
            check(f"모바일 {tlabel} 가로 오버플로 없음", ok, ov)
        # 모바일 홈 전체
        mp.goto(base + "/", wait_until="networkidle")
        mp.wait_for_timeout(1200)
        ok, ov = overflow_ok(mp)
        check("모바일 홈 재확인 오버플로", ok, ov)
        mctx.close()

        browser.close()

    # 오류 정리 (파비콘·페이지 이동 중 취소된 외부 폰트 조각은 브라우저 정상 동작이라 제외하고 기록)
    report["errors"] = errs[:]
    benign = [f for f in failed if (("cdn.jsdelivr.net" in f or "fonts.gstatic.com" in f) and "ERR_ABORTED" in f)]
    report["benign_aborted"] = benign
    report["failed_requests"] = [f for f in failed if "favicon" not in f and f not in benign]
    print("\n콘솔/페이지 오류:", len(report["errors"]), report["errors"][:5])
    print("실패 요청:", len(report["failed_requests"]), report["failed_requests"][:5])
    check("콘솔·페이지 오류 0건", len(report["errors"]) == 0, len(report["errors"]))
    check("실패한 요청 0건", len(report["failed_requests"]) == 0, len(report["failed_requests"]))

    fails = [c for c in report["checks"] if not c["ok"]]
    print(f"\n결과: {len(report['checks']) - len(fails)}/{len(report['checks'])} 통과")
    if fails:
        for f in fails:
            print("  FAIL:", f["name"], "—", f["detail"][:120])
    report["summary"] = {"total": len(report["checks"]), "passed": len(report["checks"]) - len(fails), "failed": len(fails)}
    (out_dir / f"{tag}-verify-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--tag", default="local")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    httpd = None
    base = args.base.rstrip("/")
    if not base:
        httpd, base = start_local_server()
        base = base.rstrip("/")
    try:
        rep = run(base, args.tag, Path(args.out))
    finally:
        if httpd:
            httpd.shutdown()
    raise SystemExit(0 if rep.get("summary", {}).get("failed", 1) == 0 else 1)


if __name__ == "__main__":
    main()
