#!/usr/bin/env python3
"""내 위치 즉시 목록(AInstant) 실브라우저 검증 (Playwright).

  python3 scripts/verify_instant.py                                  # 로컬 dist/
  python3 scripts/verify_instant.py --base https://academy-archive-34d.pages.dev --tag live

검증 항목 (1440px 데스크톱 · 390px 모바일, 위치: 목포):
  홈(/)·/library/·/schools/·/kids/·/care/·/safety/ 접속 시 클릭 없이
  #nearHome 배너(📍 목포시 … · 가까운 순)와 #instantList 카드 목록이 바로 렌더링되는지,
  필터·정렬·찜·상세 모달, '전국 보기 전환' 시 숨김·시·군·구 그리드 유지, 위치 미허용 시 숨김,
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
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{port}"


def launch_kwargs():
    env = dict(os.environ)
    cur = env.get("LD_LIBRARY_PATH", "")
    if EXE.exists():
        env["LD_LIBRARY_PATH"] = LIBS + (":" + cur if cur else "")
        return {"executable_path": str(EXE), "env": env}
    return {"env": env}


WAIT_CARDS = ("() => { const l=document.querySelector('#instantList #list'); "
              "const s=document.getElementById('skeleton'); "
              "return l && l.querySelectorAll('.ac-card').length>0 && (!s || getComputedStyle(s).display==='none'); }")

# (경로, 배너 이름, 개수, 유형필터, 유형필터 결과, 거리순 정렬 지원 여부)
# 학교는 좌표가 없어 이름순으로 보여 주므로 배너에 '가까운 순'이라고 쓰지 않는다(dist=False).
HUBS = [
    ("/library/", "도서관·열람실", "25", "공공도서관", "5", True),
    ("/schools/", "학교·급식·학사", "73", None, None, False),
    ("/kids/", "유치원", "46", None, None, True),
    ("/care/", "돌봄·아동센터", "34", None, None, True),
    ("/safety/", "안전·스쿨존", "96", None, None, True),
]


def run(base: str, tag: str, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"base": base, "tag": tag, "checks": [], "errors": [], "failed_requests": [], "shots": []}

    def check(name, ok, detail=""):
        report["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
        print(("PASS  " if ok else "FAIL  ") + name + (f" — {detail}" if detail else ""))

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs())
        errs, failed = [], []

        def wire(page):
            page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
            page.on("requestfailed", lambda r: failed.append(f"{r.url} :: {r.failure}"))

        def overflow_ok(page):
            ov = page.evaluate("({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
            return ov["sw"] <= ov["cw"] + 1, ov

        # ---------------- 데스크톱 1440 ----------------
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1,
                                  geolocation=MOKPO, permissions=["geolocation"], locale="ko-KR")
        page = ctx.new_page()
        wire(page)

        for path, near_name, cnt, f_type, f_cnt, dist in HUBS:
            page.goto(base + path, wait_until="networkidle")
            try:
                page.wait_for_function(WAIT_CARDS, timeout=20000)
                waited = True
            except Exception:
                waited = False
            banner = page.locator("#nearHome").inner_text().replace("\n", " ") if page.locator("#nearHome").count() else ""
            inst_vis = page.locator("#instantList").is_visible()
            cards = page.locator("#instantList #list .ac-card").count()
            rc = page.locator("#instantList #resultCount").inner_text().replace(",", "") if page.locator("#instantList #resultCount").count() else ""
            srt_ok = ("가까운 순" in banner) if dist else ("가까운 순" not in banner)
            check(f"{path} 클릭 없이 즉시 목록 렌더(목포시 {near_name} {cnt}곳)",
                  waited and inst_vis and cards > 0 and rc == cnt and (f"목포시 {near_name}" in banner) and srt_ok,
                  f"카드 {cards} · 결과 {rc} · 배너 {banner[:80]}")
            # 중복 CTA 제거 확인: 배너의 '○○ 25곳 →' 초록 버튼 0, 히어로 '📍 목포시 … 보기'(.tab-cta) 숨김
            dup = page.locator("#nearHome .nearlink.on").count()
            cta_hidden = page.evaluate("()=>{const e=document.querySelector('.tab-cta'); return !e || getComputedStyle(e).display==='none';}")
            check(f"{path} 즉시 목록 펼침 시 중복 버튼 없음(배너 개수버튼 0·히어로 CTA 숨김)",
                  dup == 0 and cta_hidden, f"nearlink.on {dup} · tab-cta hidden {cta_hidden}")
            page.screenshot(path=str(out_dir / f"{tag}-desktop-{path.strip('/')}.png"), full_page=False)
            if path == "/library/":
                target = ROOT / "screenshots" / ("live-library-instant.png" if tag == "live" else "local-library-instant.png")
                page.screenshot(path=str(target))
                report["shots"].append(str(target))
            if f_type:
                page.locator(f'#instantList .fbtn[data-type="{f_type}"]').click()
                page.wait_for_timeout(400)
                rc2 = page.locator("#instantList #resultCount").inner_text().replace(",", "")
                check(f"{path} 즉시 목록 유형 필터 '{f_type}'", rc2 == f_cnt, f"{rc} → {rc2}곳")
                page.locator("#instantList #resetBtn").click()
                page.wait_for_timeout(300)

        # /library/ 상세·정렬·다른 지역 링크·전국 보기 전환
        page.goto(base + "/library/", wait_until="networkidle")
        page.wait_for_function(WAIT_CARDS, timeout=20000)
        sort_val = page.locator("#instantList #sort").input_value()
        check("/library/ 즉시 목록 기본 정렬 = 내 위치 가까운 순", sort_val == "dist", sort_val)
        page.select_option("#instantList #sort", "seat")
        page.wait_for_timeout(400)
        first_name = page.locator("#instantList #list .ac-card .ac-name").first.inner_text()
        check("/library/ 즉시 목록 정렬 변경(열람석 많은순)", page.locator("#instantList #sort").input_value() == "seat" and bool(first_name), first_name)
        page.locator("#instantList #list .ac-card .ac-main").first.click()
        page.wait_for_timeout(500)
        dlg_ok = page.evaluate("document.getElementById('detail').open")
        dname = page.locator("#dName").inner_text()
        check("/library/ 즉시 목록 카드 → 상세 모달", dlg_ok and bool(dname), dname)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        fav_btn = page.locator("#instantList #list .ac-card [data-fav-toggle]").first
        fav_btn.click()
        page.wait_for_timeout(300)
        check("/library/ 즉시 목록 카드 ★ 찜", fav_btn.inner_text() == "★ 찜됨", fav_btn.inner_text())
        fav_btn.click()
        page.wait_for_timeout(200)
        check("/library/ 다른 시·군·구 선택 링크·SEO 지역 링크 유지",
              page.locator('#nearHome a[href="#regions"]').count() >= 1 and page.locator("#priorityGrid .region-chip").count() == 27 and page.locator(".sido-block .region-chip").count() == 235,
              page.locator(".sido-block .region-chip").count())
        grid_before = page.locator("#instantList").bounding_box()
        page.locator('[data-loctog="nation"]').first.click()
        page.wait_for_timeout(400)
        nation_hidden = page.locator("#nearHome").is_hidden() and page.locator("#instantList").is_hidden()
        grid_vis = page.locator("#priorityGrid").is_visible()
        check("/library/ 전국 보기 전환 → 즉시 목록 숨김·시·군·구 그리드 표시", nation_hidden and grid_vis, f"hidden {nation_hidden} · grid {grid_vis}")
        page.locator('[data-loctog="near"]').first.click()
        page.wait_for_timeout(700)
        check("/library/ 내 위치 복귀 → 즉시 목록 다시 표시", page.locator("#instantList").is_visible() and page.locator("#instantList #list .ac-card").count() > 0,
              page.locator("#instantList #list .ac-card").count())
        ok, ov = overflow_ok(page)
        check("데스크톱 가로 오버플로 없음", ok, ov)

        # 홈(학원) 즉시 목록
        page.goto(base + "/", wait_until="networkidle")
        try:
            page.wait_for_function(WAIT_CARDS, timeout=20000)
            home_wait = True
        except Exception:
            home_wait = False
        hb = page.locator("#nearHome").inner_text().replace("\n", " ")
        hcards = page.locator("#instantList #list .ac-card").count()
        hrc = page.locator("#instantList #resultCount").inner_text().replace(",", "") if page.locator("#instantList #resultCount").count() else ""
        check("홈(/) 내 위치 즉시 학원 목록(목포시 504곳)", home_wait and page.locator("#instantList").is_visible() and hrc == "504" and "목포시 학원·교습소" in hb and "수학" in hb and "가까운 순" not in hb and page.locator("#nearHome .nearlink.on").count() == 0,
              f"카드 {hcards} · 결과 {hrc} · 배너 {hb[:80]}")
        page.screenshot(path=str(out_dir / f"{tag}-desktop-home.png"))
        # 홈 전역 검색(#q)이 즉시 목록(#aiq)과 분리되어 동작
        page.fill("#q", "목포 수학")
        page.wait_for_timeout(600)
        check("홈 전역 검색창(#q) 유지 · 즉시 목록 검색창(#aiq) 분리", page.locator("#qd").is_visible() and page.locator("#aiq").count() == 1 and page.locator("#q").count() == 1)
        page.keyboard.press("Escape")

        ctx.close()

        # ---------------- 모바일 390 ----------------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1,
                                   geolocation=MOKPO, permissions=["geolocation"], locale="ko-KR")
        mp = mctx.new_page()
        wire(mp)
        for path, near_name, cnt, _ft, _fc, dist in [("/", "학원·교습소", "504", None, None, False)] + HUBS:
            mp.goto(base + path, wait_until="networkidle")
            try:
                mp.wait_for_function(WAIT_CARDS, timeout=20000)
                waited = True
            except Exception:
                waited = False
            banner = mp.locator("#nearHome").inner_text().replace("\n", " ") if mp.locator("#nearHome").count() else ""
            cards = mp.locator("#instantList #list .ac-card").count()
            ok, ov = overflow_ok(mp)
            srt_ok = ("가까운 순" in banner) if dist else ("가까운 순" not in banner)
            check(f"[390] {path} 즉시 목록 렌더(목포시 {near_name} {cnt}곳)·오버플로 없음",
                  waited and mp.locator("#instantList").is_visible() and cards > 0 and srt_ok and ok,
                  f"카드 {cards} · {ov}")
            if path == "/library/":
                mp.screenshot(path=str(out_dir / f"{tag}-mobile-library.png"))
                mp.screenshot(path=str(ROOT / "screenshots" / ("live-library-instant-mobile.png" if tag == "live" else "local-library-instant-mobile.png")))
                mp.locator("#instantList #list .ac-card .ac-main").first.click()
                mp.wait_for_timeout(500)
                check("[390] /library/ 즉시 목록 카드 → 상세 모달", mp.evaluate("document.getElementById('detail').open") and bool(mp.locator("#dName").inner_text()), mp.locator("#dName").inner_text())
                mp.screenshot(path=str(out_dir / f"{tag}-mobile-library-modal.png"))
                mp.keyboard.press("Escape")
                mp.wait_for_timeout(200)
        # 모바일 전국 보기 전환
        mp.goto(base + "/library/", wait_until="networkidle")
        mp.wait_for_function(WAIT_CARDS, timeout=20000)
        mp.locator('[data-loctog="nation"]').first.click()
        mp.wait_for_timeout(400)
        check("[390] /library/ 전국 보기 전환 → 즉시 목록 숨김", mp.locator("#instantList").is_hidden() and mp.locator("#priorityGrid").is_visible())
        mctx.close()

        # ---------------- 위치 미허용(전국 기본) ----------------
        nctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        np_ = nctx.new_page()
        wire(np_)
        np_.goto(base + "/library/", wait_until="networkidle")
        np_.wait_for_timeout(700)
        check("위치 없음 → 즉시 목록 숨김·시·군·구 그리드 먼저", np_.locator("#instantList").is_hidden() and np_.locator("#priorityGrid").is_visible())
        nctx.close()

        browser.close()

    report["errors"] = errs
    report["failed_requests"] = failed
    check("콘솔·페이지 오류 0건", len(errs) == 0, errs[:5])
    check("실패한 요청 0건", len(failed) == 0, failed[:5])
    passed = sum(1 for c in report["checks"] if c["ok"])
    total = len(report["checks"])
    (out_dir / f"report-{tag}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n결과: {passed}/{total} 통과")
    return 0 if passed == total else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    httpd = None
    if args.base:
        base, tag = args.base.rstrip("/"), args.tag or "live"
    else:
        httpd, base = start_local_server()
        tag = args.tag or "local"
    out_dir = Path(args.out) if args.out else ROOT / "screenshots" / f"instant-{tag}"
    try:
        code = run(base, tag, out_dir)
    finally:
        if httpd:
            httpd.shutdown()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
