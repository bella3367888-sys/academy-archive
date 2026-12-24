# -*- coding: utf-8 -*-
"""우리동네 시리즈 공통 — 홈 맨 위 ‘📍 내 위치부터 눌러 주세요’ 강조 바 (2026-12-22).

김동균 님 요청(`[#52890]`)으로 위치 기반 포털 11곳의 홈 첫 화면 맨 위에
브랜드 컬러의 컴팩트한 강조 바를 붙인다.

- `bar(trigger, state, events='')`  → 홈 본문 맨 위에 넣을 HTML(인라인 스크립트 포함)
- `css(accent=, accent_d=, soft=, line=, ink=, shadow=)` → 사이트 CSS 끝에 더할 규칙

인라인 스크립트는 각 사이트가 원래 쓰던 위치 핸들러를 그대로 호출한다.
  - trigger: 클릭 시 실행할 JS (기존 위치 버튼 클릭 또는 공개 함수 호출)
  - state:   위치가 설정된 상태면 `{label:'목포시'}`(라벨 없으면 `{label:''}`), 아니면 `null` 를 돌려주는 JS
  - events:  상태가 바뀔 때 울리는 이벤트를 listen 하는 JS 한 줄(선택)
"""

_CSS = """
/* ── 📍 먼저 내 동네를 눌러 주세요 [클릭!] — 홈 맨 위 강조 바 (2026-12-22) ── */
.loccta{display:flex;align-items:center;justify-content:flex-start;gap:10px;margin:10px 0 14px;padding:9px 10px 9px 12px;border-radius:16px;
 background:linear-gradient(135deg,__SOFT__ 0%,#fff 80%);border:1px solid __LINE__;
 box-shadow:0 12px 26px -22px __SHADOW__;box-sizing:border-box;position:relative;z-index:2;text-align:left}
.loccta-ic{flex:0 0 36px;width:36px;height:36px;border-radius:12px;display:grid;place-items:center;font-size:18px;line-height:1;
 background:linear-gradient(150deg,__ICON_FROM__,__ICON_TO__);color:#fff;
 box-shadow:0 8px 16px -10px __ICON_TO__}
.loccta-tx{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:2px;line-height:1.3}
.loccta-row{display:flex;align-items:center;justify-content:flex-start;gap:10px;min-width:0}
.loccta-t{display:block;flex:0 1 auto;min-width:0;font-size:14.5px;font-weight:900;letter-spacing:-.02em;color:__INK__;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.loccta-s{display:block;font-size:11.5px;font-weight:700;letter-spacing:-.02em;color:__ACCENT_D__;opacity:.92;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.loccta-s[hidden]{display:none}
.loccta-btn{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;min-height:38px;padding:0 15px;border:0;
 border-radius:999px;background:linear-gradient(180deg,__ACCENT__,__ACCENT_D__);color:#fff;font-family:inherit;
 font-size:13px;font-weight:900;letter-spacing:-.01em;line-height:1.1;cursor:pointer;white-space:nowrap;
 box-shadow:0 10px 18px -12px __ACCENT_D__}
.loccta-btn:hover{filter:brightness(1.07)}
.loccta-btn:disabled,.loccta.is-busy .loccta-btn{opacity:.82;cursor:default}
.loccta-btn:focus-visible{outline:3px solid __ACCENT__;outline-offset:2px}
.loccta.is-busy .loccta-ic{animation:loccta-pulse 1s ease-in-out infinite}
@keyframes loccta-pulse{50%{transform:scale(.9)}}
.loccta.is-set{padding-top:8px;padding-bottom:8px}
@media(max-width:420px){
 .loccta{gap:8px;padding:8px 9px 8px 10px;border-radius:14px;margin:8px 0 12px}
 .loccta-ic{flex-basis:32px;width:32px;height:32px;border-radius:10px;font-size:16px}
 .loccta-row{gap:8px}
 .loccta-t{font-size:13.5px}
 .loccta-s{font-size:10.8px}
 .loccta-btn{min-height:36px;padding:0 11px;font-size:12.5px}
}
"""


def css(accent="var(--accent)", accent_d="var(--accent-d)", soft="var(--soft)",
        line="var(--line)", ink="var(--ink)", shadow="rgba(15,23,42,.28)",
        icon_from=None, icon_to=None):
    icon_from = icon_from or accent
    icon_to = icon_to or accent_d
    return (_CSS.replace("__ACCENT_D__", accent_d).replace("__ACCENT__", accent)
            .replace("__SOFT__", soft).replace("__LINE__", line)
            .replace("__SHADOW__", shadow).replace("__INK__", ink)
            .replace("__ICON_FROM__", icon_from).replace("__ICON_TO__", icon_to))


_HTML = """<section class="loccta" id="locCta" aria-label="내 동네로 찾기">
  <span class="loccta-ic" aria-hidden="true">📍</span>
  <span class="loccta-tx"><span class="loccta-row"><b class="loccta-t">먼저 내 동네를 눌러 주세요</b><button type="button" class="loccta-btn" id="locCtaBtn" aria-label="내 동네 찾기 클릭">클릭!</button></span><span class="loccta-s">내 주변 가까운 곳을 바로 찾아 드릴게요</span></span>
</section>
<script>(function(){
  var el=document.getElementById('locCta'); if(!el||el.dataset.lcb==='1') return; el.dataset.lcb='1';
  var t=el.querySelector('.loccta-t'), s=el.querySelector('.loccta-s'), b=el.querySelector('.loccta-btn');
  var timer=null;
  function getState(){ try { return (function(){ __STATE__ })(); } catch(e){ return null; } }
  function sync(){
    var st=getState();
    if(st){
      el.classList.add('is-set');
      t.textContent=(st.label ? st.label+' 주변 기준' : '내 위치 주변 기준');
      s.hidden=true;
      el.classList.remove('is-busy'); b.disabled=false; clearTimeout(timer);
      b.textContent='다시 찾기';
    } else if(!el.classList.contains('is-busy')){
      el.classList.remove('is-set');
      t.textContent='먼저 내 동네를 눌러 주세요';
      s.hidden=false;
      b.textContent='클릭!';
    }
    el.dataset.state = st ? 'set' : 'unset';
  }
  b.addEventListener('click', function(){
    if(el.classList.contains('is-busy')) return;
    el.classList.add('is-busy'); b.disabled=true; b.textContent='위치 확인 중…';
    try { __TRIGGER__ } catch(e){ }
    [120,500,1200,2500,5000,8000].forEach(function(ms){ setTimeout(sync, ms); });
    clearTimeout(timer);
    timer=setTimeout(function(){ el.classList.remove('is-busy'); b.disabled=false; sync(); }, 11000);
  });
  __EVENTS__
  document.addEventListener('click', function(e){ if(e.target && e.target.closest && e.target.closest('#locCta')) return; setTimeout(sync, 80); });
  document.addEventListener('change', function(){ setTimeout(sync, 80); });
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', sync); else sync();
  window.addEventListener('load', sync);
  setInterval(function(){ if(!document.hidden) sync(); }, 2000);
})();</script>"""


def bar(trigger, state, events=""):
    """홈 본문 맨 위에 붙일 강조 바 HTML. trigger/state/events 는 JS 문자열."""
    return (_HTML.replace("__TRIGGER__", " ".join(trigger.split()))
                 .replace("__STATE__", " ".join(state.split()))
                 .replace("__EVENTS__", events.strip()))


# 자주 쓰는 상태 표현 도우미 -------------------------------------------------
def state_from_geo(global_name, label_expr):
    """AGeo/MPGeo 류(전역 객체 + state().coords + active())의 상태 JS."""
    return (
        "var G=window.%s; if(!G) return null; var st=G.state(); "
        "if(!st.coords || st.mode!=='near') return null; var a=G.active(); "
        "return {label:(a && a.primary && (%s)) || ''};" % (global_name, label_expr)
    )


def state_from_localstorage(key):
    """localStorage[key] 에 좌표({lat,...})가 있으면 설정 상태로 본다."""
    return (
        "try { var o=JSON.parse(localStorage.getItem(%r)||'null'); "
        "if(o && (isFinite(o.lat) || o.sido)) return {label:''}; } catch(e){} return null;" % key
    )
