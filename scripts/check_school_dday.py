#!/usr/bin/env python3
"""학교 상세 모달 학사일정 D-day 배지 실측 검증 (Playwright · 390×844).

  python3 scripts/check_school_dday.py                 # 로컬 dist/
  python3 scripts/check_school_dday.py --base https://academy.jeonnampost.kr

목포덕인고등학교(#Q10-7140213)·목포백련초등학교(#Q10-8502101) 상세 모달을 실제로 열어
D-day 배지 개수·텍스트, 가로 넘침, 콘솔 오류를 확인하고 스크린샷을 저장한다.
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
SHOTS = ROOT / "screenshots"
EXE = Path("/workspace/.pw/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell")
LIBS = "/workspace/.libs/usr/lib/x86_64-linux-gnu:/workspace/.sysroot/usr/lib/x86_64-linux-gnu"
PAGE = "/schools/" + urllib.parse.quote("전라남도-목포시") + ".html"
TARGETS = [
    ("목포덕인고등학교", "Q10-7140213", "live-390-deokin-fixed"),
    ("목포백련초등학교", "Q10-8502101", "live-390-baekryeon-fixed"),
]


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


def run(base: str, tag: str):
    res = {"base": base, "tag": tag, "results": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, **launch_kwargs())
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        for name, sid, shot_name in TARGETS:
            page.goto(base + PAGE + "#" + sid, wait_until="networkidle")
            page.wait_for_function("() => document.getElementById('detail') && document.getElementById('detail').open", timeout=20000)
            page.wait_for_timeout(600)
            info = page.evaluate("""() => {
              const dlg = document.getElementById('detail');
              const dds = Array.from(document.querySelectorAll('#dDday .dd')).map(e => e.textContent.trim());
              const sched = Array.from(document.querySelectorAll('#dSched .sched-item')).map(e => e.innerText.replace(/\\s+/g,' ').trim());
              const sw = document.documentElement.scrollWidth, cw = document.documentElement.clientWidth;
              const r = dlg.getBoundingClientRect();
              return {title: document.getElementById('dName').textContent, dds, sched, sw, cw, dlgW: Math.round(r.width), open: dlg.open};
            }""")
            page.screenshot(path=str(SHOTS / f"{shot_name}.png"))
            info["name"] = name
            info["sid"] = sid
            info["shot"] = str(SHOTS / f"{shot_name}.png")
            info["overflow"] = info["sw"] - info["cw"]
            res["results"].append(info)
            print(f"[{name}] 배지 {len(info['dds'])}개: {info['dds']}")
            print(f"    가로 넘침 {info['overflow']}px · 모달 폭 {info['dlgW']}px · 일정 {len(info['sched'])}건")
            for s in info["sched"]:
                print("     -", s)
        res["console_errors"] = errors
        print("콘솔 에러:", len(errors), errors[:5])
        browser.close()
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--tag", default="local")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    httpd = None
    base = a.base
    if not base:
        httpd, base = start_local_server()
    out = run(base, a.tag)
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    if httpd:
        httpd.shutdown()
