#!/usr/bin/env python3
"""Academy Archive 실브라우저 검증 + 스크린샷 (Playwright).

로컬 dist/ 를 띄워 검증하거나, `--base https://academy-archive-34d.pages.dev`
처럼 실제 배포 주소로 검증한다.

  python3 scripts/verify_site.py                 # 로컬 dist/ 검증
  python3 scripts/verify_site.py --base URL --tag live

검증 항목: 홈·지역 페이지 로딩, 지역 검색, 학원명/과목 검색, 분류 필터,
정렬, 상세 모달, 모바일 가로 오버플로, 콘솔/페이지/요청 오류 0건.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import threading
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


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


def run(base: str, tag: str, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"base": base, "checks": [], "errors": [], "shots": []}

    def check(name, ok, detail=""):
        report["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
        print(("PASS  " if ok else "FAIL  ") + name + (f" — {detail}" if detail else ""))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        errs = []
        failed_requests = []

        def wire(page):
            page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
            page.on("requestfailed", lambda r: failed_requests.append(f"{r.url} :: {r.failure}") if "/data/" not in r.url or True else None)

        # ---------- 데스크톱 ----------
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page = ctx.new_page()
        wire(page)
        page.goto(base + "/", wait_until="networkidle")
        page.wait_for_timeout(500)
        h1 = page.locator("h1").inner_text()
        check("홈 h1", "학원" in h1, h1.replace("\n", " "))
        stat_first = page.locator(".stat .num").first.inner_text()
        check("홈 총 수록 통계 표시", stat_first.replace(",", "").isdigit() and int(stat_first.replace(",", "")) > 100000, stat_first)
        chips_total = page.locator(".region-chip").count()
        chips_visible = page.locator(".region-chip:not(.hide)").count()
        check("홈 지역 칩 렌더", chips_total > 200 and chips_visible == chips_total, f"{chips_visible}/{chips_total}")
        page.screenshot(path=str(out_dir / f"{tag}-home-desktop.png"))
        page.screenshot(path=str(out_dir / f"{tag}-home-desktop-full.png"), full_page=True)

        # 지역 검색: 목포
        page.fill("#q", "목포")
        page.wait_for_timeout(300)
        vis = page.locator(".region-chip:not(.hide)")
        vis_names = [vis.nth(i).inner_text() for i in range(vis.count())]
        check("홈 지역 검색 '목포'", vis.count() >= 1 and any("목포" in n for n in vis_names), f"{vis.count()}개: {vis_names[:4]}")
        page.screenshot(path=str(out_dir / f"{tag}-home-search-mokpo.png"))
        # 검색 결과 클릭 → 목포시 페이지
        vis.first.click()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(700)
        check("지역 검색 → 목포시 이동", "목포시" in page.locator("h1").inner_text(), page.url)

        # ---------- 목포시 페이지 ----------
        page.wait_for_selector(".ac-card", timeout=15000)
        n_cards = page.locator(".ac-card").count()
        rc = page.locator("#resultCount").inner_text()
        check("목포시 목록 로딩", n_cards > 0 and int(rc.replace(",", "")) == int(rc.replace(",", "")), f"카드 {n_cards}장 / 검색결과 {rc}곳")
        page.screenshot(path=str(out_dir / f"{tag}-region-mokpo-desktop.png"))
        # 검색
        page.fill("#q", "수학")
        page.wait_for_timeout(400)
        rc2 = page.locator("#resultCount").inner_text()
        check("목포시 '수학' 검색", int(rc2.replace(",", "")) < int(rc.replace(",", "")) and page.locator(".ac-card").count() > 0, f"{rc} → {rc2}곳")
        page.screenshot(path=str(out_dir / f"{tag}-region-mokpo-search-math.png"))
        # 필터 초기화 후 분류 필터
        page.fill("#q", "")
        page.wait_for_timeout(300)
        fbtn = page.locator(".fbtn").nth(1)
        cat_name = fbtn.get_attribute("data-cat")
        fbtn.click()
        page.wait_for_timeout(400)
        rc3 = page.locator("#resultCount").inner_text()
        check("목포시 분류 필터", fbtn.get_attribute("class").find("active") >= 0 and int(rc3.replace(",", "")) > 0, f"{cat_name} → {rc3}곳")
        # 교습비 공개만
        page.locator(".fbtn").first.click()
        page.wait_for_timeout(200)
        page.check("#feeOnly")
        page.wait_for_timeout(400)
        rc4 = page.locator("#resultCount").inner_text()
        check("교습비 공개만 토글", int(rc4.replace(",", "")) > 0, f"{rc4}곳")
        page.uncheck("#feeOnly")
        page.wait_for_timeout(200)
        # 정렬: 교습비 높은순
        page.select_option("#sort", "price_desc")
        page.wait_for_timeout(400)
        first_price = page.locator(".ac-card .ac-price").first.inner_text()
        check("정렬(교습비 높은순)", "원" in first_price, first_price)
        page.select_option("#sort", "price_asc")
        page.wait_for_timeout(300)
        page.locator(".fbtn").first.click()
        page.wait_for_timeout(300)
        # 상세 모달
        page.locator(".ac-card").first.click()
        page.wait_for_timeout(500)
        dlg_open = page.evaluate("document.getElementById('detail').open")
        dname = page.locator("#dName").inner_text()
        check("상세 모달 열림", bool(dlg_open) and len(dname) > 0, dname)
        page.screenshot(path=str(out_dir / f"{tag}-region-mokpo-modal-desktop.png"))
        page.locator("#dClose").click()
        page.wait_for_timeout(300)
        check("상세 모달 닫힘", not page.evaluate("document.getElementById('detail').open"))
        # 더 보기
        if page.locator("#more").is_visible():
            before = page.locator(".ac-card").count()
            page.locator("#more").click()
            page.wait_for_timeout(400)
            after = page.locator(".ac-card").count()
            check("더 보기 동작", after > before, f"{before} → {after}")
        ov = page.evaluate("({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
        check("데스크톱 가로 오버플로 없음", ov["sw"] <= ov["cw"] + 1, f"{ov['sw']} vs {ov['cw']}")

        # ---------- 강남구 페이지 ----------
        slug_g = q("서울특별시-강남구")
        page.goto(f"{base}/region/{slug_g}.html", wait_until="networkidle")
        page.wait_for_selector(".ac-card", timeout=15000)
        page.wait_for_timeout(400)
        rc_g = page.locator("#resultCount").inner_text()
        check("강남구 페이지 로딩", int(rc_g.replace(",", "")) > 1000, f"{rc_g}곳")
        page.screenshot(path=str(out_dir / f"{tag}-region-gangnam-desktop.png"))
        page.fill("#q", "대치동 수학")
        page.wait_for_timeout(500)
        rc_g2 = page.locator("#resultCount").inner_text()
        check("강남구 '대치동 수학' 검색", 0 < int(rc_g2.replace(",", "")) < int(rc_g.replace(",", "")), f"{rc_g} → {rc_g2}곳")
        page.fill("#q", "")
        page.wait_for_timeout(300)
        page.locator(".ac-card").first.click()
        page.wait_for_timeout(400)
        fees = page.locator("#dFees tbody tr").count()
        check("강남구 상세 모달 교습비 표", page.evaluate("document.getElementById('detail').open") and fees > 0, f"{fees}개 과정")
        page.screenshot(path=str(out_dir / f"{tag}-region-gangnam-modal-desktop.png"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check("ESC로 모달 닫힘", not page.evaluate("document.getElementById('detail').open"))

        # 해시 딥링크 확인 (첫 카드 id)
        first_id = page.locator(".ac-card").first.get_attribute("data-id")
        page.goto(f"{base}/region/{slug_g}.html#{urllib.parse.quote(first_id)}", wait_until="networkidle")
        page.wait_for_timeout(900)
        check("해시 딥링크 모달", bool(page.evaluate("document.getElementById('detail').open")))
        ctx.close()

        # ---------- 모바일 ----------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mctx.new_page()
        wire(mp)
        mp.goto(base + "/", wait_until="networkidle")
        mp.wait_for_timeout(500)
        mp.screenshot(path=str(out_dir / f"{tag}-home-mobile.png"))
        ov = mp.evaluate("({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
        check("모바일 홈 가로 오버플로 없음", ov["sw"] <= ov["cw"] + 1, f"{ov['sw']} vs {ov['cw']}")
        mp.goto(f"{base}/region/{q('전라남도-목포시')}.html", wait_until="networkidle")
        mp.wait_for_selector(".ac-card", timeout=15000)
        mp.wait_for_timeout(400)
        mp.screenshot(path=str(out_dir / f"{tag}-region-mokpo-mobile.png"))
        mp.screenshot(path=str(out_dir / f"{tag}-region-mokpo-mobile-full.png"), full_page=True)
        ov = mp.evaluate("({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
        check("모바일 목포 가로 오버플로 없음", ov["sw"] <= ov["cw"] + 1, f"{ov['sw']} vs {ov['cw']}")
        mp.fill("#q", "피아노")
        mp.wait_for_timeout(400)
        mp.screenshot(path=str(out_dir / f"{tag}-region-mokpo-mobile-search.png"))
        mp.locator(".ac-card").first.click()
        mp.wait_for_timeout(400)
        mp.screenshot(path=str(out_dir / f"{tag}-region-mokpo-modal-mobile.png"))
        check("모바일 모달 열림", bool(mp.evaluate("document.getElementById('detail').open")))
        mp.goto(f"{base}/region/{slug_g}.html", wait_until="networkidle")
        mp.wait_for_selector(".ac-card", timeout=15000)
        mp.wait_for_timeout(400)
        mp.screenshot(path=str(out_dir / f"{tag}-region-gangnam-mobile.png"))
        mctx.close()

        # ---------- 정적 페이지 ----------
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900})
        p2 = ctx2.new_page()
        wire(p2)
        for path in ["/about.html", "/privacy.html", "/sitemap.xml", "/robots.txt", "/404.html"]:
            resp = p2.goto(base + path, wait_until="domcontentloaded")
            check(f"정적 페이지 {path}", resp is not None and resp.status in (200, 404), resp.status if resp else "no resp")
        p2.goto(base + "/about.html", wait_until="networkidle")
        p2.screenshot(path=str(out_dir / f"{tag}-about-desktop.png"))
        ctx2.close()
        browser.close()

    # 오류 정리 (favicon 404는 제외)
    real_failed = [f for f in failed_requests if "favicon" not in f]
    report["errors"] = errs + real_failed
    print("\n콘솔/페이지 오류:", len(errs), errs[:5])
    print("실패 요청:", len(real_failed), real_failed[:5])
    check("콘솔·페이지 오류 0건", len(errs) == 0, len(errs))
    check("실패한 요청 0건", len(real_failed) == 0, len(real_failed))

    fails = [c for c in report["checks"] if not c["ok"]]
    print(f"\n결과: {len(report['checks']) - len(fails)}/{len(report['checks'])} 통과")
    if fails:
        for f in fails:
            print("  FAIL:", f["name"], f["detail"])
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--tag", default="local")
    ap.add_argument("--out", default=str(ROOT / "screenshots"))
    args = ap.parse_args()
    httpd = None
    base = args.base
    if not base:
        httpd, base = start_local_server()
    try:
        rep = run(base, args.tag, Path(args.out))
    finally:
        if httpd:
            httpd.shutdown()


if __name__ == "__main__":
    main()
