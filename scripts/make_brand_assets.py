#!/usr/bin/env python3
"""우리동네좋은학원 앱 아이콘·파비콘·OG 카드 생성기 (Pillow 전용).

출력
  assets/icons/icon-192.png, icon-512.png            (any, 둥근 모서리)
  assets/icons/icon-maskable-192.png, -512.png       (maskable, 꽉 찬 배경 + 안전원)
  assets/icons/apple-touch-icon.png (180)
  assets/icons/favicon-16x16.png, favicon-32x32.png, favicon.ico (16/32/48)
  assets/og/og-card.png, og-card.webp (1200×630)
  assets/icons/icon.svg                              (헤더 인라인 로고와 같은 도안)

아이콘 원본: assets/icon-master.png (512×512 RGBA, 둥근 모서리 바깥 투명)
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

import numpy as np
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

MASTER = ROOT / "assets" / "icon-master.png"


def make_svg() -> str:
    """헤더·파비콘용 icon.svg — 256px PNG를 data URI로 넣은 자체 완결 SVG."""
    im = _master(256)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="우리동네좋은학원">'
            f'<image width="256" height="256" href="data:image/png;base64,{b64}"/></svg>\n')


def _master(size: int) -> Image.Image:
    return Image.open(MASTER).convert("RGBA").resize((size, size), Image.LANCZOS)


def rim_color(img: Image.Image) -> tuple:
    """테두리 메인 컬러 — 가장자리 2~6px 띠의 중간값."""
    arr = np.asarray(img)
    ring = np.concatenate([arr[2:6, 10:-10, :3].reshape(-1, 3), arr[-6:-2, 10:-10, :3].reshape(-1, 3),
                           arr[10:-10, 2:6, :3].reshape(-1, 3), arr[10:-10, -6:-2, :3].reshape(-1, 3)])
    return tuple(int(v) for v in np.median(ring, axis=0))


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def icon_image(size: int, rounded: bool, safe: bool = False) -> Image.Image:
    """assets/icon-master.png에서 아이콘 생성. safe=True 면 테두리색 풀블리드 maskable."""
    src = _master(size)
    if rounded and not safe:
        return src
    inner = max(1, int(round(size * (0.88 if safe else 1.0))))
    art = _master(inner)
    if safe:
        canvas = Image.new("RGBA", (size, size), rim_color(src) + (255,))
    else:
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(art, ((size - inner) // 2, (size - inner) // 2))
    return canvas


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
    (OUT_ICONS / "icon.svg").write_text(make_svg(), encoding="utf-8")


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
