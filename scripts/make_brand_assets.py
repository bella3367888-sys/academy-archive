#!/usr/bin/env python3
"""우리동네좋은학원 앱 아이콘·파비콘·OG 카드 생성기 (Pillow 전용).

출력
  assets/icons/icon-192.png, icon-512.png            (any, 둥근 모서리)
  assets/icons/icon-maskable-192.png, -512.png       (maskable, 꽉 찬 배경 + 안전원)
  assets/icons/apple-touch-icon.png (180)
  assets/icons/favicon-16x16.png, favicon-32x32.png, favicon.ico (16/32/48)
  assets/og/og-card.png, og-card.webp (1200×630)
  assets/icons/icon.svg                              (헤더 인라인 로고와 같은 도안)

심볼: 깊은 숲색 라운드 사각형 위에 흰색 학사모(모자)와 금색 술.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_ICONS = ROOT / "assets" / "icons"
OUT_OG = ROOT / "assets" / "og"
FONT_BOLD = "/workspace/.fonts/NotoSansKR-Bold-static.ttf"
FONT_REG = "/workspace/.fonts/NotoSansKR-Regular-static.ttf"
FONT_VAR = "/workspace/.fonts/NotoSansKR.ttf"

BOX = 1024
S = 4  # 작업 해상도 = 1024 * 4

GREEN_1 = (47, 122, 92)
GREEN_2 = (23, 61, 46)
GOLD = (243, 217, 164)
GOLD_D = (179, 131, 63)

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#2F7A5C"/><stop offset="1" stop-color="#173D2E"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="30" height="30" rx="9" fill="url(#g)"/>
  <path d="M5.6 13.1 16 8.1l10.4 5-10.4 5-10.4-5z" fill="#fff"/>
  <path d="M9.6 15.5v3.9c0 1.7 2.9 3 6.4 3s6.4-1.3 6.4-3v-3.9L16 19.1l-6.4-3.6z" fill="#F3D9A4"/>
  <path d="M26.4 13.2v6.1" stroke="#F3D9A4" stroke-width="1.7" stroke-linecap="round"/>
  <circle cx="26.4" cy="20.1" r="1.35" fill="#F3D9A4"/>
</svg>
"""


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_cap(d: ImageDraw.ImageDraw, ox: float, oy: float, scale: float):
    """1024 좌표계 기준 학사모를 (ox, oy) 중심·scale 배율로 그린다."""
    def P(x, y):
        return (ox + (x - 512) * scale, oy + (y - 512) * scale)

    # 모자 윗판(마름모) — 살짝 부드러운 모서리를 위해 볼록 다각형
    d.polygon([P(512, 258), P(812, 402), P(512, 546), P(212, 402)], fill=(255, 255, 255))
    # 모자 아래 부분(둥근 사각 + 타원)
    x0, y0 = P(326, 498)
    x1, y1 = P(698, 650)
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(64 * scale), fill=GOLD)
    ex0, ey0 = P(326, 574)
    ex1, ey1 = P(698, 738)
    d.ellipse([ex0, ey0, ex1, ey1], fill=GOLD)
    # 술(줄 + 방울)
    lx0, ly0 = P(808, 406)
    lx1, ly1 = P(808, 606)
    d.line([lx0, ly0, lx1, ly1], fill=GOLD, width=max(2, int(20 * scale)))
    cx, cy = P(808, 636)
    r = 30 * scale
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GOLD)


def icon_image(size: int, rounded: bool, safe: bool = False) -> Image.Image:
    """size×size 정사각 아이콘."""
    w = size * 4
    img = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    # 대각선 그라데이션 배경
    grad = Image.new("RGB", (w, w))
    px = grad.load()
    for y in range(0, w, 4):
        for x in range(0, w, 4):
            t = (x + y) / (2.0 * (w - 1))
            c = lerp(GREEN_1, GREEN_2, t)
            for dy in range(4):
                for dx in range(4):
                    if x + dx < w and y + dy < w:
                        px[x + dx, y + dy] = c
    mask = Image.new("L", (w, w), 0)
    md = ImageDraw.Draw(mask)
    if rounded:
        md.rounded_rectangle([0, 0, w - 1, w - 1], radius=int(w * 0.22), fill=255)
    else:
        md.rectangle([0, 0, w - 1, w - 1], fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    scale = 0.72 if safe else 0.86
    draw_cap(d, w / 2, w / 2 + (0 if not safe else w * 0.005), scale * (w / 1024))
    return img.resize((size, size), Image.LANCZOS)


def make_icons():
    OUT_ICONS.mkdir(parents=True, exist_ok=True)
    icon_image(512, True).save(OUT_ICONS / "icon-512.png")
    icon_image(192, True).save(OUT_ICONS / "icon-192.png")
    icon_image(512, False, True).save(OUT_ICONS / "icon-maskable-512.png")
    icon_image(192, False, True).save(OUT_ICONS / "icon-maskable-192.png")
    icon_image(180, True).save(OUT_ICONS / "apple-touch-icon.png")
    icon_image(16, True).save(OUT_ICONS / "favicon-16x16.png")
    icon_image(32, True).save(OUT_ICONS / "favicon-32x32.png")
    ico = icon_image(256, True)
    ico.save(OUT_ICONS / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    (OUT_ICONS / "icon.svg").write_text(SVG, encoding="utf-8")


def font(size: int, bold: bool = True):
    for p in ((FONT_BOLD, FONT_REG) if bold else (FONT_REG, FONT_BOLD)):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            pass
    try:
        f = ImageFont.truetype(FONT_VAR, size)
        try:
            f.set_variation_by_name("Bold" if bold else "Regular")
        except Exception:
            pass
        return f
    except OSError:
        return ImageFont.load_default()


def rounded_paste(base: Image.Image, fg: Image.Image, xy, radius=0):
    base.paste(fg, xy, fg if fg.mode == "RGBA" else None)


def make_og():
    OUT_OG.mkdir(parents=True, exist_ok=True)
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), (247, 245, 239))
    d = ImageDraw.Draw(img)
    # 상단 숲색 띠 그라데이션
    for y in range(0, 250):
        c = lerp((232, 243, 236), (247, 245, 239), y / 250)
        d.line([(0, y), (W, y)], fill=c)
    # 왼쪽 세로 포인트 바
    d.rounded_rectangle([0, 0, 18, H], radius=0, fill=GREEN_2)

    badge = icon_image(112, True)
    rounded_paste(img, badge, (78, 66))

    f_title = font(70)
    f_sub = font(40)
    f_line = font(27, False)
    f_chip = font(24)
    f_small = font(21, False)

    d.text((214, 56), "우리동네좋은학원", font=f_title, fill=(23, 50, 39))
    d.text((216, 146), "전국 학원·교습소 교습비 비교", font=f_small, fill=(31, 93, 69))

    d.text((80, 250), "전국 학원·교습소", font=f_sub, fill=(35, 42, 38))
    d.text((80, 306), "138,459곳 교습비 한눈에", font=font(54), fill=(23, 70, 52))
    d.text((82, 394), "시·군·구별 교습비 비교 · 내 주변 가까운 순 · 학원 나란히 비교", font=f_line, fill=(84, 94, 86))

    chips = ["수학", "영어", "피아노", "미술", "코딩", "독서실 제외"]
    x = 80
    for c in chips:
        tw = d.textlength(c, font=f_chip)
        w = int(tw + 44)
        d.rounded_rectangle([x, 464, x + w, 514], radius=25, fill=(255, 255, 255), outline=(153, 196, 172), width=2)
        d.text((x + 22, 469), c, font=f_chip, fill=(23, 78, 57))
        x += w + 12

    d.text((80, 566), "교육부 나이스(NEIS) · 시·도교육청 공개 데이터 기준", font=f_small, fill=(112, 121, 113))
    right = "academy-archive-34d.pages.dev"
    rw = d.textlength(right, font=f_small)
    d.text((W - 80 - rw, 566), right, font=f_small, fill=(31, 93, 69))

    img.save(OUT_OG / "og-card.png", optimize=True)
    img.save(OUT_OG / "og-card.webp", quality=88, method=6)


def main():
    make_icons()
    make_og()
    print("브랜드 자산 생성 완료:", OUT_ICONS, OUT_OG)


if __name__ == "__main__":
    main()
