# -*- coding: utf-8 -*-
"""우리동네+ 전 사이트 공통 교차 링크(상단 드롭다운 · 푸터 · 관련 생활포털).

2026-12-22 김동균 님 요청 — 14개 생활사이트 + 통합 허브(hub.jeonnampost.kr)를
모든 사이트 헤더 드롭다운과 푸터, 본문 하단 '관련 생활포털' 추천으로 연결한다.
2026-12-22 10:30 — 전남포스트(jeonnampost.kr)를 완전 분리(우리동네에서 제외)하고 14개 기준으로 정리.
2026-12-22 17:20 — 15번째 포털 `housing`(우리동네 임대주택·청약, housing.jeonnampost.kr) 추가 → 15개 기준.
2026-12-23 — 신규 2개 포털 `fish`(우리동네 수산물 시세)·`food`(우리동네 착한·인증 맛집) 추가 → 17개 기준.

규칙
- 기본 <select> 금지 → 커스텀 버튼(.xl-btn) + 패널(.xl-panel) 로 구현.
- 모든 사이트에서 그대로 쓸 수 있게 클래스는 전부 `xl-` 접두사.
- 각 사이트 색감은 CSS 변수(--xl-accent)로만 주입한다.
"""

PORTALS = {
    # 그룹 A · 여행·도구
    "ferry": dict(name="섬배편", url="https://ferry.jeonnampost.kr", emoji="⛴️",
                  tag="목포·신안 섬 여객선·물때", color="#0B4F6C"),
    "fish": dict(name="우리동네 수산물 시세", url="https://fish.jeonnampost.kr", emoji="🐟",
                 tag="목포·신안·전남 수협 실경매가", color="#0052CC"),
    "tools": dict(name="모두의도구100+", url="https://tools.jeonnampost.kr", emoji="🧰",
                  tag="생활 계산·업무 도구 106종", color="#4F46E5"),
    # 그룹 B · 건강·돌봄·안전
    "med": dict(name="우리동네병원약국", url="https://med.jeonnampost.kr", emoji="🏥",
                tag="비급여 진료비·야간진료·약국", color="#0F766E"),
    "care": dict(name="우리동네요양돌봄", url="https://care.jeonnampost.kr", emoji="🧓",
                 tag="요양병원·요양원·돌봄", color="#1E5631"),
    "health": dict(name="우리동네 건강박사", url="https://health.jeonnampost.kr", emoji="🩺",
                   tag="약·영양제·검진·증상", color="#2563EB"),
    "memorial": dict(name="우리동네장례·추모", url="https://memorial.jeonnampost.kr", emoji="🕯️",
                     tag="장례식장·화장장·봉안당", color="#2E3440"),
    # 그룹 C · 가족·배움·반려
    "academy": dict(name="우리동네좋은학원", url="https://academy.jeonnampost.kr", emoji="🎓",
                    tag="학원·학교·유치원·도서관", color="#1D4ED8"),
    "moms": dict(name="우리동네산후조리원", url="https://moms.jeonnampost.kr", emoji="🤱",
                 tag="산후조리원 2주 요금", color="#BE6B78"),
    "pet": dict(name="우리동네동물병원", url="https://pet.jeonnampost.kr", emoji="🐾",
                tag="동물병원·동물약국·진료비", color="#EA580C"),
    "job": dict(name="우리동네국비지원", url="https://job.jeonnampost.kr", emoji="💼",
                tag="국민내일배움카드 국비·자부담 0원", color="#4338CA"),
    # 그룹 D · 돈·복지·나들이
    "welfare": dict(name="우리동네복지·지원금", url="https://welfare.jeonnampost.kr", emoji="🎁",
                    tag="복지·지원금·소상공인", color="#1E3A8A"),
    "rate": dict(name="우리동네최고금리", url="https://rate.jeonnampost.kr", emoji="💰",
                 tag="예·적금 최고금리·세후이자", color="#0F172A"),
    "camp": dict(name="우리동네힐링캠프", url="https://camp.jeonnampost.kr", emoji="🏕️",
                 tag="캠핑장·글램핑·휴양림", color="#2D4A3E"),
    "play": dict(name="우리동네박물관·체험관", url="https://play.jeonnampost.kr", emoji="🏛️",
                 tag="박물관·미술관·과학관·무료", color="#312E81"),
    "housing": dict(name="우리동네 임대주택·청약", url="https://housing.jeonnampost.kr", emoji="🏠",
                    tag="공공임대 공고·청약·줍줍", color="#16222E", ic="#A9752B"),
    "food": dict(name="우리동네 착한·인증 맛집", url="https://food.jeonnampost.kr", emoji="🍜",
                 tag="착한가격·백년가게·인증맛집", color="#9B1D20"),
    # 통합 허브
    "hub": dict(name="우리동네+ 통합 허브", url="https://hub.jeonnampost.kr", emoji="🧭",
                tag="17개 사이트 통합검색·내 주변", color="#0F2D5C"),
}

GROUPS = [
    ("여행·도구", ["ferry", "fish", "tools", "hub"]),
    ("건강·돌봄·안전", ["med", "care", "health", "memorial"]),
    ("가족·배움·반려", ["academy", "moms", "pet", "job"]),
    ("돈·복지·나들이", ["welfare", "rate", "housing", "camp", "play", "food"]),
]

# 사이트별 '관련 생활포털' 추천 (key, 한 줄 설명)
RELATED = {
    "med": [("health", "약·영양제·증상·검진 수치"), ("care", "요양병원·요양원 비교")],
    "care": [("memorial", "장례식장·화장·봉안 요금"), ("med", "병원비·야간진료·약국"),
             ("welfare", "노인 복지·지원금")],
    "health": [("med", "병원비·야간진료·약국"), ("pet", "동물병원·동물약국")],
    "pet": [("health", "약·영양제·증상·검진"), ("camp", "반려견 동반 캠핑 체크")],
    "moms": [("welfare", "출산·육아 지원금"), ("academy", "어린이집·돌봄·유치원")],
    "academy": [("moms", "산후조리원 2주 요금"), ("welfare", "교육·양육 지원금")],
    "camp": [("ferry", "목포·신안 섬 여행"), ("fish", "목포·신안 수산물 실경매 시세"),
             ("food", "착한·인증 맛집"), ("pet", "반려견 동반 캠핑 체크")],
    "memorial": [("care", "요양병원·요양원 돌봄"), ("welfare", "장제급여·복지 지원금")],
    "welfare": [("moms", "출산·육아 지원금"), ("job", "국비 훈련·자부담 0원"),
                ("rate", "예·적금 최고금리"), ("housing", "임대주택·청약·줍줍")],
    "ferry": [("fish", "목포·신안 수산물 실경매 시세"), ("camp", "섬·바다 캠핑"),
              ("play", "박물관·미술관·과학관")],
    "fish": [("ferry", "목포·신안 섬 여객선·물때"), ("food", "목포·전남 착한·인증 맛집"),
             ("camp", "바다·섬 캠핑")],
    "food": [("play", "박물관·미술관·과학관 무료"), ("ferry", "목포·신안 섬 여행"),
             ("camp", "캠핑장·글램핑·휴양림")],
    "tools": [("hub", "17개 사이트 통합검색"), ("welfare", "복지·지원금 찾기")],
    "job": [("welfare", "복지·지원금·소상공인 지원"), ("academy", "학원·학교·유치원·도서관"),
            ("hub", "17개 사이트 통합검색")],
    "rate": [("welfare", "복지·지원금"), ("job", "국비 훈련과정"),
             ("housing", "임대주택·청약·줍줍")],
    "housing": [("welfare", "복지·지원금·소상공인"), ("rate", "예·적금 최고금리")],
    "play": [("camp", "캠핑장·글램핑·휴양림"), ("ferry", "목포·신안 섬 여행"),
             ("food", "착한·인증 맛집")],
    # hub 는 통합 허브라 자체 포털 런처가 있으므로 관련 배너 없음
}

# 상단 드롭다운 버튼 이름과 아이콘
NAV_LABEL = "우리동네+ 전체"

# 사이트별 강조색 (드롭다운 버튼·관련 카드 포인트)
ACCENT = {
    "ferry": "#0B4F6C", "tools": "#4F46E5",
    "med": "#0F766E", "care": "#1E5631", "health": "#2563EB", "memorial": "#2E3440",
    "academy": "#1D4ED8", "moms": "#BE6B78", "pet": "#EA580C", "job": "#4338CA",
    "welfare": "#1E3A8A", "rate": "#0F172A", "camp": "#2D4A3E", "play": "#312E81",
    "housing": "#16222E", "food": "#9B1D20", "fish": "#0052CC", "hub": "#0F2D5C",
}


def _a(key: str, site: str, cls: str = "") -> str:
    p = PORTALS[key]
    on = ' aria-current="true"' if key == site else ""
    c = (" " + cls) if cls else ""
    return (f'<a class="xl-item{c}"{on} href="{p["url"]}" title="{p["name"]} — {p["tag"]}">'
            f'<span class="xl-ic" style="--c:{p.get("ic", p["color"])}" aria-hidden="true">{p["emoji"]}</span>'
            f'<span class="xl-tx"><b>{p["name"]}</b><small>{p["tag"]}</small></span></a>')


def nav_html(site: str, side: str = "left") -> str:
    """상단 헤더 드롭다운(커스텀 버튼 + 패널). side='right' 면 오른쪽 정렬 패널."""
    accent = ACCENT.get(site, "#0F172A")
    cols = []
    for title, keys in GROUPS:
        items = "".join(_a(k, site) for k in keys)
        cols.append(f'<section class="xl-col" aria-label="{title}"><h3 class="xl-cat">{title}</h3>{items}</section>')
    on_cls = " xl-r" if side == "right" else ""
    return (
        f'<div class="xl-nav{on_cls}" style="--xl-accent:{accent}">'
        f'<button type="button" class="xl-btn" aria-haspopup="true" aria-expanded="false" '
        f'aria-controls="xlPanel" id="xlBtn" aria-label="우리동네+ 전체 생활포털 메뉴">'
        f'<span class="xl-btn-ic" aria-hidden="true">🧭</span>'
        f'<span class="xl-btn-t">{NAV_LABEL}</span>'
        f'<span class="xl-caret" aria-hidden="true">▾</span></button>'
        f'<div class="xl-panel" id="xlPanel" role="menu" aria-label="우리동네+ 생활포털 전체" hidden>'
        f'<div class="xl-cols">{"".join(cols)}</div>'
        f'<a class="xl-hub" href="{PORTALS["hub"]["url"]}" title="우리동네+ 통합 허브">'
        f'<span>🧭 우리동네+ 통합 허브 — 17개 사이트 한눈에 보기</span><span aria-hidden="true">→</span></a>'
        f'</div></div>'
    )


def footer_html(site: str) -> str:
    """푸터 공통 교차 링크 — 4개 카테고리로 정리한 생활포털 링크."""
    accent = ACCENT.get(site, "#0F172A")
    cols = []
    for title, keys in GROUPS:
        links = "".join(f'<a href="{PORTALS[k]["url"]}" title="{PORTALS[k]["tag"]}">{PORTALS[k]["emoji"]} {PORTALS[k]["name"]}</a>'
                        for k in keys)
        cols.append(f'<div class="xl-foot-col"><h4>{title}</h4>{links}</div>')
    return (f'<div class="xl-foot" role="navigation" aria-label="우리동네+ 생활포털 바로가기" '
            f'style="--xl-accent:{accent}"><div class="xl-foot-in"><p class="xl-foot-h">'
            f'<b>우리동네+ 생활포털</b><span>17개 생활 정보 사이트를 한 곳에서</span></p>'
            f'<div class="xl-foot-grid">{"".join(cols)}</div></div></div>')


def related_html(site: str) -> str:
    """본문 하단·푸터 위 '관련 생활포털' 추천 배너."""
    rel = RELATED.get(site) or []
    if not rel:
        return ""
    accent = ACCENT.get(site, "#0F172A")
    cards = []
    for key, why in rel:
        p = PORTALS[key]
        cards.append(
            f'<a class="xl-rel-card" href="{p["url"]}" style="--c:{p.get("ic", p["color"])}">'
            f'<span class="xl-rel-ic" aria-hidden="true">{p["emoji"]}</span>'
            f'<span class="xl-rel-tx"><b>{p["name"]}</b><small>{why} →</small></span></a>')
    return (f'<aside class="xl-rel" aria-label="관련 생활포털" style="--xl-accent:{accent}">'
            f'<p class="xl-rel-h">관련 생활포털 <span>이런 곳도 함께 보세요</span></p>'
            f'<div class="xl-rel-grid">{"".join(cards)}</div></aside>')


CSS = r"""
/* ===== 우리동네+ 공통 교차 링크 (xl-) 2026-12-22 ===== */
.xl-nav{position:relative;display:inline-flex;align-items:center;vertical-align:middle;font-family:inherit;z-index:60}
.xl-btn{display:inline-flex;align-items:center;gap:5px;height:34px;padding:0 11px;border:1px solid rgba(148,163,184,.5);border-radius:999px;background:rgba(255,255,255,.92);color:#0F172A;font:inherit;font-size:12.5px;font-weight:800;letter-spacing:-.01em;line-height:1;cursor:pointer;white-space:nowrap;transition:border-color .15s,color .15s}
.xl-btn:hover,.xl-btn[aria-expanded="true"]{border-color:var(--xl-accent,#0F172A);color:var(--xl-accent,#0F172A)}
.xl-btn-ic{font-size:13px;line-height:1}
.xl-caret{font-size:9px;opacity:.65;transition:transform .15s}
.xl-btn[aria-expanded="true"] .xl-caret{transform:rotate(180deg)}
.xl-panel{position:fixed;top:64px;left:12px;right:12px;z-index:99999;width:auto;max-width:calc(100vw - 24px);max-height:72vh;overflow-y:auto;box-sizing:border-box;padding:14px 14px 12px;background:#fff;color:#0F172A;border:1px solid #E2E8F0;border-radius:18px;box-shadow:0 26px 60px -20px rgba(15,23,42,.42);text-align:left;line-height:1.25;overscroll-behavior:contain}
.xl-panel[hidden]{display:none}
.xl-cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px 12px}
.xl-cat{margin:0 0 5px;padding:0 6px;font-size:11px;font-weight:800;letter-spacing:.02em;color:#64748B}
.xl-item{display:flex;gap:8px;align-items:center;padding:6px 6px;border-radius:10px;text-decoration:none;color:inherit}
.xl-item:hover,.xl-item[aria-current="true"]{background:#F1F5F9}
.xl-ic{flex:none;width:26px;height:26px;border-radius:8px;display:inline-flex;align-items:center;justify-content:center;font-size:14px;background:color-mix(in srgb,var(--c,#64748B) 13%,#fff)}
.xl-tx{display:flex;flex-direction:column;min-width:0}
.xl-tx b{font-size:12.5px;font-weight:800;color:#0F172A;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.xl-tx small{font-size:10.5px;color:#64748B;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.xl-hub{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:11px;padding:10px 12px;border-radius:12px;background:#0F172A;color:#fff;text-decoration:none;font-size:12px;font-weight:800}
.xl-hub:hover{background:#1E293B;color:#fff}
/* 푸터 공통 교차 링크 */
.xl-foot{width:100%;margin-top:18px;text-align:left;font-size:12px;line-height:1.5}
.xl-foot-h{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 8px;margin:0 0 8px}
.xl-foot-h b{font-size:12.5px;font-weight:800}
.xl-foot-h span{font-size:11px;opacity:.65}
.xl-foot-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px 14px}
.xl-foot-col h4{margin:0 0 4px;font-size:11px;font-weight:800;opacity:.65;letter-spacing:.02em}
.xl-foot-col a{display:inline-block;margin:0 8px 2px 0;color:inherit;text-decoration:none;opacity:.9}
.xl-foot-col a:hover{opacity:1;text-decoration:underline}
/* 관련 생활포털 추천 */
.xl-rel{margin:26px auto 0;width:100%;max-width:1080px;padding:0 16px;box-sizing:border-box;text-align:left}
.xl-rel-h{margin:0 0 9px;font-size:13px;font-weight:800;letter-spacing:-.01em}
.xl-rel-h span{margin-left:6px;font-size:11.5px;font-weight:600;opacity:.6}
.xl-rel-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:9px}
.xl-rel-card{display:flex;gap:10px;align-items:center;padding:12px 14px;border:1px solid #E2E8F0;border-radius:14px;background:#fff;text-decoration:none;color:#0F172A;transition:border-color .15s,box-shadow .15s}
.xl-rel-card:hover{border-color:var(--c,#0F172A);box-shadow:0 8px 22px -14px rgba(15,23,42,.35)}
.xl-rel-ic{flex:none;width:34px;height:34px;border-radius:10px;display:inline-flex;align-items:center;justify-content:center;font-size:17px;background:color-mix(in srgb,var(--c,#64748B) 13%,#fff)}
.xl-rel-tx{display:flex;flex-direction:column;min-width:0}
.xl-rel-tx b{font-size:12.5px;font-weight:800}
.xl-rel-tx small{font-size:11px;color:#64748B}
@media(max-width:420px){
 .xl-btn-t{display:none}
 .xl-btn{padding:0 9px}
}
@media(max-width:640px){
 .xl-panel{position:fixed;left:12px;right:12px;top:64px;width:auto;max-width:calc(100vw - 24px);max-height:72vh;overflow-y:auto;z-index:99999;padding:12px 12px 10px}
 .xl-cols{grid-template-columns:1fr;gap:2px}
 .xl-col{padding-bottom:4px;border-bottom:1px solid #F1F5F9}
 .xl-col:last-child{border-bottom:0}
 .xl-item{padding:6px 4px}
 .xl-rel{padding:0 14px}
 .xl-foot-grid{grid-template-columns:1fr}
}
"""

JS = r"""
/* 우리동네+ 공통 교차 링크 드롭다운 열기/닫기 — 뷰포트 기준 fixed 배치(모바일 좌우 잘림 방지) */
(function(){
  function init(){
    var nav=document.querySelector('.xl-nav'); if(!nav) return;
    var btn=nav.querySelector('.xl-btn'), panel=nav.querySelector('.xl-panel');
    if(!btn||!panel) return;
    if(panel.parentNode!==document.body) document.body.appendChild(panel);
    function place(){
      var vw=document.documentElement.clientWidth, vh=window.innerHeight||document.documentElement.clientHeight;
      var r=btn.getBoundingClientRect();
      if(vw<=640){
        var m=12;
        panel.style.left=m+'px'; panel.style.right=m+'px'; panel.style.width='auto';
        panel.style.maxWidth='calc(100vw - '+(2*m)+'px)';
        var top=Math.round(r.bottom+8); if(top<8) top=8;
        var mh=Math.min(Math.round(vh*0.72), vh-top-12); if(mh<140) mh=140;
        panel.style.top=top+'px'; panel.style.maxHeight=mh+'px';
      } else {
        var m2=8;
        var w=Math.min(660, vw-2*m2);
        panel.style.width=w+'px'; panel.style.maxWidth='none'; panel.style.right='auto';
        var left=r.right-w; if(left<m2) left=m2; if(left+w>vw-m2) left=vw-m2-w;
        panel.style.left=Math.round(left)+'px';
        var top2=Math.round(r.bottom+8); if(top2<8) top2=8;
        var mh2=Math.min(Math.round(vh*0.8), vh-top2-12); if(mh2<160) mh2=160;
        panel.style.top=top2+'px'; panel.style.maxHeight=mh2+'px';
      }
      panel.style.overflowY='auto';
    }
    function setOpen(open){ panel.hidden=!open; btn.setAttribute('aria-expanded', open?'true':'false'); if(open) place(); }
    btn.addEventListener('click', function(e){ e.preventDefault(); e.stopPropagation(); setOpen(panel.hidden); });
    document.addEventListener('click', function(e){ if(panel.hidden) return; if(!nav.contains(e.target)&&!panel.contains(e.target)) setOpen(false); });
    document.addEventListener('keydown', function(e){ if(e.key==='Escape'&&!panel.hidden){ setOpen(false); btn.focus(); } });
    window.addEventListener('resize', function(){ if(!panel.hidden) place(); });
    window.addEventListener('scroll', function(){ if(!panel.hidden) place(); }, {passive:true});
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def css() -> str:
    return CSS


def js() -> str:
    return JS
