import html
import json
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

SITE_URL = os.environ.get("SITE_URL", "https://academy-archive-34d.pages.dev").strip().rstrip("/")
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT", "").strip()
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "champ8@naver.com").strip()

DATA_PATH = Path("data/academies.json")
DIST_DIR = Path("dist")
ACA_DIR = DIST_DIR / "academy"
REGION_DIR = DIST_DIR / "region"

COMMON_CSS = """
  :root {
    --bg: #faf8f3;
    --card: #ffffff;
    --ink: #1f2421;
    --muted: #5f6660;
    --forest: #1f3a2e;
    --gold: #c9975b;
    --border: #e6e2d8;
  }
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
    background: var(--bg);
    color: var(--ink);
    margin: 0;
    line-height: 1.65;
  }
  .wrap { max-width: 880px; margin: 0 auto; padding: 28px 16px 64px; }
  header.top {
    border-bottom: 1px solid var(--border);
    padding-bottom: 16px;
    margin-bottom: 24px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
  }
  .brand { font-size: 17px; font-weight: 800; color: var(--forest); text-decoration: none; }
  .brand span { color: var(--gold); }
  .nav { font-size: 13px; color: var(--muted); }
  .nav a { color: var(--forest); text-decoration: none; font-weight: 600; }
  .badge { display: inline-block; background: var(--forest); color: #fff; font-size: 12px; padding: 3px 10px; border-radius: 999px; font-weight: 700; }
  .badge.gold { background: #7a6c5d; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 22px; margin: 16px 0; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { padding: 12px 10px; border-bottom: 1px solid #efece4; text-align: left; }
  th { width: 30%; color: var(--muted); background: #fcfbf8; font-weight: 600; }
  .price { font-weight: 800; color: var(--forest); white-space: nowrap; }
  .ad-slot { background: #f3efe6; border: 1px dashed var(--gold); border-radius: 10px; padding: 20px; text-align: center; color: #7a6c5d; margin: 20px 0; font-size: 13px; }
  footer { margin-top: 48px; padding-top: 20px; border-top: 1px solid var(--border); font-size: 12px; color: var(--muted); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
  footer a { color: var(--muted); text-decoration: none; margin-left: 12px; }
"""


def adsense_head_tag() -> str:
    if not ADSENSE_CLIENT:
        return ""
    return f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={html.escape(ADSENSE_CLIENT)}" crossorigin="anonymous"></script>'


def ad_slot(label: str, style: str = "") -> str:
    """ADSENSE_CLIENT가 설정된 경우에만 광고 자리를 출력한다(미설정 시 빈 점선 박스 금지)."""
    if not ADSENSE_CLIENT:
        return ""
    style_attr = f' style="{style}"' if style else ""
    return f'<div class="ad-slot"{style_attr}>{html.escape(label)}</div>'


def footer_html() -> str:
    return '<footer><span>교육부 나이스(NEIS) 학원·교습소 공공데이터 기반</span><span><a href="/about.html">서비스 소개</a><a href="/privacy.html">개인정보처리방침</a></span></footer>'


def slugify(text: str) -> str:
    return re.sub(r"[^0-9a-zA-Z가-힣]+", "-", text).strip("-")


def region_label_of(row: dict) -> str:
    parts = row.get("addr", "").split()
    if len(parts) >= 2:
        return f"{parts[0]} {parts[1]}"
    return f"{row.get('sido', '')} {row.get('sigungu', '')}".strip() or "기타지역"


def fmt_tuition(val: int) -> str:
    return f"월 {val:,}원" if val and val > 0 else "학원 직접 문의"


def render_academy_page(a: dict, region_label: str, region_slug: str) -> str:
    name = html.escape(a["name"])
    addr = html.escape(a["addr"])
    cat = html.escape(a["category"])
    course = html.escape(a["course"])
    t_str = fmt_tuition(a.get("tuition", 0))
    cap = f"{a.get('capacity', 0)}명" if a.get("capacity") else "-"
    canonical = f"{SITE_URL}/academy/{a['id']}.html"

    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "EducationalOrganization",
        "name": a["name"],
        "address": a["addr"],
        "url": canonical,
    }, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{name} 교습비·수강료·과목 안내 ({region_label}) | 전국 학원비 아카이브</title>
  <meta name="description" content="{region_label} {name}({cat}) 공식 등록 교습비({t_str}), 교습과정({course}), 정원 및 주소 안내.">
  <link rel="canonical" href="{canonical}">
  <script type="application/ld+json">{json_ld}</script>
  {adsense_head_tag()}
  <style>{COMMON_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <a class="brand" href="/">ACADEMY<span>ARCHIVE</span></a>
    <div class="nav"><a href="/">전국 목록</a> &gt; <a href="/region/{region_slug}.html">{html.escape(region_label)}</a></div>
  </header>
  <span class="badge">{cat}</span>
  <span class="badge gold">{html.escape(a.get('type', '학원'))}</span>
  <h1 style="font-size:26px;margin:12px 0 6px;">{name}</h1>
  <p style="color:var(--muted);margin-top:0;">{addr}</p>
  {ad_slot("Google AdSense 광고 영역 (상단 반응형)")}
  <div class="card">
    <h2 style="font-size:18px;margin-top:0;">학원 기본 및 교습비 정보</h2>
    <table>
      <tr><th>학원명</th><td>{name}</td></tr>
      <tr><th>분류</th><td>{cat} ({html.escape(a.get('type', '학원'))})</td></tr>
      <tr><th>주요 교습과정</th><td>{course}</td></tr>
      <tr><th>공식 등록 교습비</th><td class="price">{t_str}</td></tr>
      <tr><th>정원</th><td>{cap}</td></tr>
      <tr><th>소재지</th><td>{addr}</td></tr>
    </table>
    <p style="font-size:12px;color:var(--muted);margin:14px 0 0;">* 교육청 등록 기준이며, 교재비·모의고사비 등 기타 경비 및 실제 반별 수강료는 학원에 직접 확인해 주세요.</p>
  </div>
  {ad_slot("Google AdSense 광고 영역 (하단 멀티플렉스)")}
  {footer_html()}
</div>
</body>
</html>"""


def render_region_page(region_label: str, items: list[dict]) -> str:
    cats = sorted({i["category"] for i in items})
    btns = ['<button class="fbtn active" onclick="filterCat(\'ALL\', this)">전체</button>'] + [
        f'<button class="fbtn" onclick="filterCat(\'{html.escape(c)}\', this)">{html.escape(c)}</button>' for c in cats
    ]
    cards = "".join(
        f"""<a class="item" href="/academy/{a['id']}.html" data-cat="{html.escape(a['category'])}">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <span class="badge">{html.escape(a['category'])}</span>
            <span class="price">{fmt_tuition(a.get('tuition', 0))}</span>
          </div>
          <div style="font-size:17px;font-weight:700;">{html.escape(a['name'])}</div>
          <div style="font-size:13px;color:var(--muted);">{html.escape(a['course'])} · {html.escape(a['addr'])}</div>
        </a>"""
        for a in sorted(items, key=lambda x: (x.get("tuition") or 9999999, x["name"]))
    )

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(region_label)} 학원·교습소 교습비(수강료) 비교 ({len(items)}곳)</title>
  <meta name="description" content="{html.escape(region_label)} 지역 영어·수학·입시·예체능 학원 {len(items)}곳의 공식 등록 수강료 비교.">
  {adsense_head_tag()}
  <style>
    {COMMON_CSS}
    .item {{ display:block; background:#fff; border:1px solid var(--border); border-radius:12px; padding:16px 20px; margin-bottom:12px; text-decoration:none; color:inherit; }}
    .item:hover {{ border-color:var(--forest); }}
    .filter-bar {{ display:flex; gap:8px; margin-bottom:18px; flex-wrap:wrap; }}
    .fbtn {{ border:1px solid var(--border); background:#fff; padding:6px 14px; border-radius:999px; cursor:pointer; font-size:13px; font-weight:600; }}
    .fbtn.active {{ background:var(--forest); color:#fff; border-color:var(--forest); }}
  </style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <a class="brand" href="/">ACADEMY<span>ARCHIVE</span></a>
    <div class="nav"><a href="/">← 전국 지역 목록</a></div>
  </header>
  <h1 style="margin:0 0 6px;">{html.escape(region_label)} 학원·교습소 교습비 비교</h1>
  <p style="color:var(--muted);margin-top:0;">총 {len(items)}개 학원 · 수강료 낮은순 정렬</p>
  <div class="filter-bar">{''.join(btns)}</div>
  <div id="list">{cards}</div>
  {footer_html()}
</div>
<script>
  function filterCat(cat, btn) {{
    document.querySelectorAll('.fbtn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    document.querySelectorAll('#list .item').forEach(el => {{
      el.style.display = (cat === 'ALL' || el.dataset.cat === cat) ? 'block' : 'none';
    }});
  }}
</script>
</body>
</html>"""


def render_index_page(regions: dict[str, list[dict]], total_count: int) -> str:
    chips = "".join(
        f'<a class="chip" href="/region/{slugify(label)}.html" data-name="{html.escape(label)}">'
        f'{html.escape(label)} <span>({len(items)}곳)</span></a>'
        for label, items in sorted(regions.items(), key=lambda x: len(x[1]), reverse=True)
    )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>전국 학원·교습소 교습비(수강료) 비교 아카이브</title>
  <meta name="description" content="교육부 나이스(NEIS) 공식 데이터 기반 전국 {total_count}개 학원·교습소의 수강료를 지역별로 비교하세요.">
  {adsense_head_tag()}
  <style>
    {COMMON_CSS}
    input {{ width:100%; padding:14px 16px; font-size:16px; border:1px solid #d5cfc2; border-radius:10px; margin:16px 0 24px; background:#fff; }}
    .grid {{ display:flex; flex-wrap:wrap; gap:10px; }}
    .chip {{ background:#fff; border:1px solid var(--border); border-radius:10px; padding:12px 16px; text-decoration:none; color:var(--ink); font-size:14px; font-weight:700; }}
    .chip:hover {{ border-color:var(--forest); background:var(--forest); color:#fff; }}
    .chip span {{ font-weight:400; opacity:0.75; margin-left:4px; }}
  </style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <a class="brand" href="/">ACADEMY<span>ARCHIVE</span></a>
    <div class="nav">총 {total_count}개 학원 수록</div>
  </header>
  <h1 style="margin:0 0 8px;">전국 학원·교습소 교습비 비교</h1>
  <p style="color:var(--muted);margin-top:0;">영어·수학·입시·예체능·코딩 학원의 교육청 공식 등록 수강료를 지역별로 빠르게 찾아보세요.</p>
  <input id="q" type="search" placeholder="지역명 검색 (예: 목포, 무안, 광주, 강남구, 수원)..." oninput="filterRegions()">
  <div class="grid" id="grid">{chips}</div>
  {ad_slot("Google AdSense 메인 광고 슬롯", "margin-top:32px;")}
  {footer_html()}
</div>
<script>
  function filterRegions() {{
    const q = document.getElementById('q').value.trim().toLowerCase();
    document.querySelectorAll('#grid .chip').forEach(el => {{
      el.style.display = el.dataset.name.toLowerCase().includes(q) ? 'inline-block' : 'none';
    }});
  }}
</script>
</body>
</html>"""


def render_static_page(title: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)} | ACADEMY ARCHIVE</title>
  {adsense_head_tag()}<style>{COMMON_CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="top"><a class="brand" href="/">ACADEMY<span>ARCHIVE</span></a><div class="nav"><a href="/">← 홈으로</a></div></header>
  <div class="card"><h1 style="margin-top:0;font-size:24px;">{html.escape(title)}</h1>{body_html}</div>
  {footer_html()}
</div>
</body>
</html>"""


def main():
    ACA_DIR.mkdir(parents=True, exist_ok=True)
    REGION_DIR.mkdir(parents=True, exist_ok=True)

    items = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    regions = defaultdict(list)
    urls = [f"{SITE_URL}/", f"{SITE_URL}/about.html", f"{SITE_URL}/privacy.html"]

    for a in items:
        r_label = region_label_of(a)
        r_slug = slugify(r_label)
        regions[r_label].append(a)
        (ACA_DIR / f"{a['id']}.html").write_text(render_academy_page(a, r_label, r_slug), encoding="utf-8")
        urls.append(f"{SITE_URL}/academy/{a['id']}.html")

    for r_label, r_items in regions.items():
        r_slug = slugify(r_label)
        (REGION_DIR / f"{r_slug}.html").write_text(render_region_page(r_label, r_items), encoding="utf-8")
        urls.append(f"{SITE_URL}/region/{r_slug}.html")

    (DIST_DIR / "index.html").write_text(render_index_page(regions, len(items)), encoding="utf-8")
    (DIST_DIR / "about.html").write_text(
        render_static_page("서비스 소개", f"<p>ACADEMY ARCHIVE는 교육부 나이스(NEIS) 학원·교습소 공공데이터를 바탕으로 전국 학원 교습비를 지역별로 정리한 정보 아카이브입니다.</p><p>문의: {html.escape(CONTACT_EMAIL)}</p>"),
        encoding="utf-8",
    )
    (DIST_DIR / "privacy.html").write_text(
        render_static_page("개인정보처리방침", f"<p>본 사이트는 별도 회원가입이나 개인정보를 수집하지 않으며, Google AdSense 광고 게재를 위해 쿠키가 사용될 수 있습니다.</p><p>문의: {html.escape(CONTACT_EMAIL)}</p>"),
        encoding="utf-8",
    )
    (DIST_DIR / "404.html").write_text(
        render_static_page("페이지를 찾을 수 없습니다 (404)", '<p>요청하신 페이지가 없습니다. <a href="/">홈으로 이동</a></p>'),
        encoding="utf-8",
    )

    if ADSENSE_CLIENT:
        pub_id = ADSENSE_CLIENT.replace("ca-", "")
        (DIST_DIR / "ads.txt").write_text(f"google.com, {pub_id}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")

    today = datetime.now().strftime("%Y-%m-%d")
    entries = "\n".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    (DIST_DIR / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}\n</urlset>',
        encoding="utf-8",
    )
    (DIST_DIR / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    print(f"빌드 완료: 지역 {len(regions)}개 + 학원 {len(items)}곳 + 필수페이지 3종 생성")


if __name__ == "__main__":
    main()
