/* 우리동네좋은학원 통합 검색·현재 위치 모듈
   - AGeo: 브라우저 위치(좌표 localStorage 저장·재사용, 권한 허용 시 무음 자동 갱신)와
     '내 위치 기준 가까운 순 ↔ 전국 보기' 모드를 모든 페이지가 공유한다.
   - ASearch: /data/search_index.json(235개 시·군·구 + 동네 + 과목 키워드 통계)을 읽어
     홈(#q/#qd)과 서브페이지 헤더(#gs/#gsd)의 검색 드롭다운 결과를 만든다.
     전국 13만 곳 전체를 내려받지 않고, 지역·과목 조합을 해당 시·군·구 페이지 딥링크(?q=)로 연결한다. */
(function () {
  if (window.ASearch) return;
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /* ================================================================
     AGeo — 현재 위치 공유(전 탭·전 페이지) + 위치 기준 UI 바
     localStorage: ag_geo_v1 = {lat,lng,ts,src}, ag_geo_mode_v1 = 'near'|'nation'
     ================================================================ */
  (function () {
    if (window.AGeo) return;
    const CK = 'ag_geo_v1', MK = 'ag_geo_mode_v1';
    const listeners = [];
    let geo = null, geoP = null, silentTried = false, pending = null;
    let bound = false;

    function readCoords() {
      try {
        const s = localStorage.getItem(CK);
        if (!s) return null;
        const o = JSON.parse(s);
        if (o && isFinite(o.lat) && isFinite(o.lng)) return o;
      } catch (e) { }
      return null;
    }
    function readMode() {
      try { return localStorage.getItem(MK) === 'nation' ? 'nation' : 'near'; } catch (e) { return 'near'; }
    }
    const st = { coords: readCoords(), mode: readMode(), busy: false, err: '' };

    function emit() {
      for (const f of listeners.slice()) { try { f(); } catch (e) { } }
      try { window.dispatchEvent(new CustomEvent('ageo')); } catch (e) { }
      try { window.dispatchEvent(new CustomEvent('mpgeo')); } catch (e) { }
    }
    function saveCoords(lat, lng, src) {
      const o = { lat: Number(lat), lng: Number(lng), ts: Date.now(), src: src || 'geo' };
      try { localStorage.setItem(CK, JSON.stringify(o)); } catch (e) { }
      st.coords = o;
      return o;
    }
    function setMode(m) {
      const v = m === 'nation' ? 'nation' : 'near';
      const changed = st.mode !== v;
      st.mode = v;
      try { localStorage.setItem(MK, v); } catch (e) { }
      if (changed) emit();
    }
    function hav(la1, ln1, la2, ln2) {
      const R = 6371, rad = x => x * Math.PI / 180;
      const dp = rad(la2 - la1), dl = rad(ln2 - ln1);
      const a = Math.sin(dp / 2) * Math.sin(dp / 2) + Math.cos(rad(la1)) * Math.cos(rad(la2)) * Math.sin(dl / 2) * Math.sin(dl / 2);
      return 2 * R * Math.asin(Math.sqrt(a));
    }
    function loadGeo() {
      if (geo) return Promise.resolve(geo);
      if (!geoP) {
        geoP = fetch('/data/regions_geo.json').then(r => r.ok ? r.json() : Promise.reject()).then(d => {
          geo = d.regions || [];
          emit();
          return geo;
        }).catch(() => { geoP = null; return []; });
      }
      return geoP;
    }
    /* 가까운 시·군·구 중심 — 가장 가까운 곳 + 경계면 인접(2.5km 이내, 8km 이내) 최대 3곳 */
    function nearestPicks(lat, lng) {
      if (!geo || !geo.length) return [];
      const list = geo.filter(g => g.lat && g.lng)
        .map(g => ({ g: g, d: hav(lat, lng, g.lat, g.lng) })).sort((a, b) => a.d - b.d);
      if (!list.length) return [];
      const d1 = list[0].d;
      const picks = [Object.assign({}, list[0].g, { d: list[0].d })];
      for (let i = 1; i < list.length && picks.length < 3; i++) {
        if (list[i].d <= d1 + 2.5 && list[i].d <= 8) picks.push(Object.assign({}, list[i].g, { d: list[i].d }));
        else break;
      }
      return picks;
    }
    /* 현재 위치 우선 검색에 쓰는 컨텍스트 — 모드가 nation 이거나 위치·좌표가 없으면 null */
    function active() {
      if (st.mode !== 'near' || !st.coords || !geo || !geo.length) return null;
      const picks = nearestPicks(st.coords.lat, st.coords.lng);
      if (!picks.length) return null;
      return { lat: st.coords.lat, lng: st.coords.lng, picks: picks, primary: picks[0], set: new Set(picks.map(p => p.slug)) };
    }
    function locate() {
      if (pending) return pending;
      if (!navigator.geolocation) {
        st.err = 'unsupported'; emit();
        return Promise.reject({ code: -1 });
      }
      pending = new Promise((resolve, reject) => {
        st.busy = true; st.err = ''; emit();
        navigator.geolocation.getCurrentPosition(pos => {
          st.busy = false;
          const c = saveCoords(pos.coords.latitude, pos.coords.longitude, 'gesture');
          st.mode = 'near'; try { localStorage.setItem(MK, 'near'); } catch (e) { }
          emit(); resolve(c);
        }, err => {
          st.busy = false;
          st.err = (err && err.code === 1) ? 'denied' : 'unavailable';
          emit(); reject(err || { code: 2 });
        }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 });
      });
      pending.then(() => { pending = null; }, () => { pending = null; });
      return pending;
    }
    /* 권한이 이미 granted 일 때만 조용히 최신 좌표로 갱신한다(권한 팝업 없음). */
    function refreshIfGranted(force) {
      if (!navigator.geolocation) return Promise.resolve(null);
      if (!navigator.permissions || !navigator.permissions.query) return Promise.resolve(null);
      if (silentTried && !force) return Promise.resolve(null);
      return navigator.permissions.query({ name: 'geolocation' }).then(pm => {
        if (pm.state !== 'granted') return null;
        if (silentTried && !force) return null;
        silentTried = true;
        return new Promise(res => {
          navigator.geolocation.getCurrentPosition(pos => {
            const c = saveCoords(pos.coords.latitude, pos.coords.longitude, 'auto');
            emit(); res(c);
          }, () => res(null), { enableHighAccuracy: false, timeout: 8000, maximumAge: 120000 });
        });
      }).catch(() => null);
    }
    /* 사용자 동작(📍 내 위치 기준): 저장 좌표가 있으면 바로 내 주변 모드로, 없으면 위치 권한을 요청한다. */
    function activate() {
      if (st.coords) {
        if (st.mode !== 'near') setMode('near');
        refreshIfGranted(true);
        return Promise.resolve(st.coords);
      }
      return locate();
    }

    /* ---- 위치 바(data-locbar) 렌더링·바인딩 ---- */
    function chev() { return '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>'; }
    function renderBar(el) {
      const cur = el.getAttribute('data-loc-region') || '';
      let h = '';
      if (st.busy) {
        h = '<span class="locmsg"><span class="locpin">📍</span> 위치 확인 중…</span>';
      } else if (st.coords && st.mode === 'near') {
        const act = active();
        const nm = act && act.primary ? act.primary.sigungu : '';
        h = '<span class="locbadge on"><span class="locpin" aria-hidden="true">📍</span> 현재 위치 기준 가까운 순' + (nm ? ' · <b>' + esc(nm) + '</b>' : '') + '</span>';
        if (act && cur && act.primary.slug !== cur) {
          const lbase = el.getAttribute('data-loc-base') || '/region/';
          const ltext = el.getAttribute('data-loc-text') || '좋은학원 보기';
          h += '<a class="loctab" href="' + lbase + esc(act.primary.slug) + '.html">' + esc(act.primary.sigungu) + ' ' + esc(ltext) + ' ' + chev() + '</a>';
        }
        h += '<button type="button" class="loctog" data-loctog="nation">전국 보기 전환</button>';
        if (st.err) h += '<span class="locerr">위치를 새로 확인하지 못해 저장된 위치를 씁니다</span>';
      } else if (st.coords) {
        h = '<span class="locbadge off"><span class="locpin" aria-hidden="true">📍</span> 전국 기준으로 보는 중</span>' +
          '<button type="button" class="loctog" data-loctog="near">📍 내 위치 기준으로 보기</button>';
      } else {
        h = '<button type="button" class="locbtn" data-loctog="near">📍 내 위치 기준</button>' +
          '<span class="lochint">누르면 내 주변 가까운 순으로 검색해요</span>';
        if (st.err) h += '<span class="locerr">' + (st.err === 'denied' ? '위치 권한이 꺼져 있어요. 브라우저 설정에서 허용해 주세요.' : (st.err === 'unsupported' ? '이 브라우저에서는 위치를 쓸 수 없어요.' : '현재 위치를 확인하지 못했어요.')) + '</span>';
      }
      el.innerHTML = h;
    }
    function bindBar(el) {
      if (!el || el.dataset.locBound === '1') return;
      el.dataset.locBound = '1';
      listeners.push(() => renderBar(el));
      renderBar(el);
    }
    function bindAll() {
      document.querySelectorAll('[data-locbar]').forEach(bindBar);
    }
    function init() {
      if (bound) return;
      bound = true;
      bindAll();
      document.addEventListener('click', e => {
        const t = e.target.closest('[data-loctog]');
        if (!t) return;
        e.preventDefault();
        if (t.dataset.loctog === 'nation') { setMode('nation'); return; }
        activate().catch(() => { });
      });
      document.addEventListener('click', e => {
        const b = e.target.closest('[data-clear]');
        if (!b) return;
        const inp = document.getElementById(b.getAttribute('data-clear'));
        if (!inp) return;
        e.preventDefault();
        inp.value = '';
        try { inp.dispatchEvent(new Event('input', { bubbles: true })); } catch (x) { }
        try { inp.focus(); } catch (x) { }
      });
      loadGeo();
      refreshIfGranted(false);
    }
    function on(fn) { listeners.push(fn); return () => { const i = listeners.indexOf(fn); if (i >= 0) listeners.splice(i, 1); }; }

    window.AGeo = {
      state: () => ({ coords: st.coords, mode: st.mode, busy: st.busy, err: st.err }),
      mode: () => st.mode,
      coords: () => st.coords,
      active: active,
      setMode: setMode,
      activate: activate,
      locate: locate,
      refreshIfGranted: refreshIfGranted,
      loadGeo: loadGeo,
      geo: () => geo,
      nearestPicks: nearestPicks,
      hav: hav,
      on: on,
      renderBars: () => { document.querySelectorAll('[data-locbar]').forEach(renderBar); }
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
  })();

  /* ================================================================
     ASearch — 지역 × 동네 × 과목 키워드 통합 검색 + 현재 위치 우선
     ================================================================ */
  const POPULAR_Q = ['목포 수학', '강남구 영어', '옥암동', '피아노', '독서실', '코딩'];
  const SUBJECT_CHIPS = ['수학', '영어', '국어', '피아노', '미술', '음악', '코딩', '독서실'];
  const SIDO_SHORT = {
    '서울특별시': '서울', '부산광역시': '부산', '대구광역시': '대구', '인천광역시': '인천', '광주광역시': '광주',
    '대전광역시': '대전', '울산광역시': '울산', '세종특별자치시': '세종', '경기도': '경기', '강원특별자치도': '강원',
    '충청북도': '충북', '충청남도': '충남', '전북특별자치도': '전북', '전라남도': '전남', '경상북도': '경북',
    '경상남도': '경남', '제주특별자치도': '제주'
  };
  const STOP_Q = new Set(['학원', '교습소', '학원비', '교습비', '추천', '좋은학원', '학원추천', '근처', '주변']);

  let IDX = null, loading = null;
  let RMAP = null, KW = null, KW_KEYS = null, DONG_KEYS = null, DONG = null;
  const REG = {}; // idx → region object

  function prep() {
    if (RMAP) return;
    RMAP = {}; KW = {}; DONG = IDX.dongs || {};
    IDX.regions.forEach((r, i) => {
      REG[i] = r;
      const add = (k, i2) => { if (!k) return; (RMAP[k] = RMAP[k] || []).push(i2); };
      add(r.sigungu, i);
      if (r.sigungu.length >= 3) add(r.sigungu.slice(0, -1), i); // 목포시 → 목포, 강남구 → 강남
      add(r.sido, i);
      if (SIDO_SHORT[r.sido]) add(SIDO_SHORT[r.sido], i);
      if (r.sido === '세종특별자치시') add('세종시', i);
    });
    // 중복 idx 제거
    Object.keys(RMAP).forEach(k => { RMAP[k] = RMAP[k].filter((v, i, a) => a.indexOf(v) === i); });
    KW_KEYS = IDX.keywords.map(x => x.k);
    IDX.keywords.forEach(x => {
      x._m = {};
      x.by.forEach(([i, c]) => { x._m[i] = c; });
      KW[x.k] = x;
    });
    DONG_KEYS = Object.keys(DONG);
  }

  function load() {
    if (IDX) return Promise.resolve();
    if (!loading) {
      const geoP = (window.AGeo && window.AGeo.loadGeo) ? window.AGeo.loadGeo() : Promise.resolve([]);
      loading = Promise.all([
        fetch('/data/search_index.json').then(r => r.ok ? r.json() : Promise.reject()),
        geoP
      ]).then(([d]) => { IDX = d; prep(); }).catch(() => { IDX = { regions: [], keywords: [], dongs: {} }; prep(); });
    }
    return loading;
  }

  const PARTICLES = ['에서', '에게', '으로', '부터', '까지', '처럼', '보다', '하고', '이랑', '까지', '에는', '에도', '이요', '까진', '랑', '요', '을', '를', '이', '가', '은', '는', '도', '에', '의', '만', '와', '과', '로', '쯤', '서'];
  function stemsOf(t) {
    const out = [t];
    let s = t;
    for (let k = 0; k < 2; k++) {
      const p = PARTICLES.find(x => s.length > x.length && s.endsWith(x));
      if (!p) break;
      s = s.slice(0, -p.length);
      if (out.indexOf(s) < 0) out.push(s);
    }
    return out;
  }
  function findDong(t) {
    const cands = stemsOf(t).filter(x => x.length >= 2);
    for (const c of cands) {
      if (DONG[c]) return { dong: c, hits: DONG[c] };
    }
    for (const c of cands) {
      if (c.length < 2) continue;
      const keys = DONG_KEYS.filter(k => k.startsWith(c));
      if (keys.length) {
        keys.sort((a, b) => DONG[b].reduce((s, x) => s + x[1], 0) - DONG[a].reduce((s, x) => s + x[1], 0));
        return { dong: keys[0], hits: DONG[keys[0]] };
      }
    }
    return null;
  }
  function findKw(t) {
    const cands = stemsOf(t).filter(x => x.length >= 2);
    for (const c of cands) if (KW[c]) return KW[c];
    let best = null;
    for (const c of cands) {
      for (const k of KW_KEYS) {
        if (k === t) return KW[k];
        if (k.includes(c) || c.includes(k)) {
          const sc = Math.min(k.length, c.length) + (c.includes(k) ? 2 : 0);
          if (!best || sc > best.sc) best = { k: k, sc: sc };
        }
      }
    }
    return best ? KW[best.k] : null;
  }
  function findRegion(t) {
    for (const c of stemsOf(t)) if (RMAP[c]) return RMAP[c];
    return null;
  }

  function analyze(q) {
    const toks = String(q || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
    const a = { toks: toks, regIdxs: [], regToks: [], dongs: [], kws: [], plain: [] };
    if (!toks.length || !IDX) return a;
    for (const t of toks) {
      const rh = findRegion(t);
      if (rh) { a.regToks.push(t); rh.forEach(i => { if (a.regIdxs.indexOf(i) < 0) a.regIdxs.push(i); }); continue; }
      const dh = findDong(t);
      if (dh) { a.dongs.push(dh); continue; }
      const kw = findKw(t);
      if (kw) { if (!a.kws.some(x => x.k === kw.k)) a.kws.push(kw); continue; }
      if (!STOP_Q.has(t)) a.plain.push(t);
    }
    return a;
  }

  function kwCnt(kw, idx) { return (kw._m && kw._m[idx]) || 0; }
  function regIdxBySlug(slug) { if (!IDX) return -1; for (let i = 0; i < IDX.regions.length; i++) if (IDX.regions[i].slug === slug) return i; return -1; }
  function won(v) { return Number(v || 0).toLocaleString('ko-KR') + '원'; }
  function qFor(a) {
    const bits = [];
    a.dongs.forEach(d => bits.push(d.dong));
    a.kws.forEach(k => bits.push(k.k));
    a.plain.forEach(p => bits.push(p));
    return bits.join(' ').trim();
  }

  function locToggleHtml(hasLoc, nearOn, act) {
    if (!hasLoc) return '';
    if (nearOn) return '<div class="syn-loc"><span>📍 ' + esc(act.primary.sigungu) + ' 기준 내 주변 우선</span>' +
      '<button type="button" class="dl-tog" data-dltog="nation">전국 전체 보기</button></div>';
    return '<div class="syn-loc off"><span>📍 전국 기준으로 보는 중</span>' +
      '<button type="button" class="dl-tog" data-dltog="near">📍 내 위치 기준으로 보기</button></div>';
  }

  function suggest() {
    const G = window.AGeo, gs = G ? G.state() : null;
    const hasLoc = !!(gs && gs.coords);
    const act = (G && hasLoc && gs.mode === 'near') ? G.active() : null;
    let h = locToggleHtml(hasLoc, !!act, act);
    if (act && IDX) {
      const pi = regIdxBySlug(act.primary.slug);
      const sg = esc(act.primary.sigungu);
      h += '<div class="sug-h">📍 ' + sg + ' 내 주변 바로가기</div><div class="syn-sug">' +
        '<a class="sug near" href="/region/' + esc(act.primary.slug) + '.html">' + sg + ' 좋은학원 보기</a>' +
        ['수학', '영어', '피아노', '미술', '코딩'].map(k => {
          const cnt = pi >= 0 && KW[k] ? kwCnt(KW[k], pi) : 0;
          if (!cnt) return '';
          return '<a class="sug near" href="/region/' + esc(act.primary.slug) + '.html?q=' + encodeURIComponent(k) + '">' + k + ' ' + cnt.toLocaleString('ko-KR') + '곳</a>';
        }).join('') + '</div>';
      if (act.picks.length > 1) {
        h += '<div class="syn-sug">' + act.picks.slice(1).map(p =>
          '<a class="sug" href="/region/' + esc(p.slug) + '.html">' + esc(p.sigungu) + ' · ' + p.n.toLocaleString('ko-KR') + '곳</a>').join('') + '</div>';
      }
    }
    h += '<div class="sug-h">🔎 인기 검색어</div><div class="syn-sug">' +
      POPULAR_Q.map(s => '<a class="sug" href="/?q=' + encodeURIComponent(s) + '">' + esc(s) + '</a>').join('') + '</div>' +
      '<div class="syn-sep"></div><div class="sug-h">📚 과목으로 찾기</div><div class="syn-sug">' +
      SUBJECT_CHIPS.map(s => '<a class="sug" href="/?q=' + encodeURIComponent(s) + '">' + esc(s) + '</a>').join('') + '</div>';
    if (IDX) {
      const picks = [['전라남도', '목포시'], ['전라남도', '무안군'], ['전라남도', '여수시'], ['전라남도', '순천시'], ['광주광역시', '북구'], ['광주광역시', '광산구']];
      const links = picks.map(([sd, sg]) => {
        const r = IDX.regions.find(x => x.sido === sd && x.sigungu === sg);
        return r ? '<a class="sug" href="/region/' + esc(r.slug) + '.html">' + esc(sg) + ' <small>' + r.n.toLocaleString('ko-KR') + '</small></a>' : '';
      }).join('');
      if (links) h += '<div class="syn-sep"></div><div class="sug-h">⚡ 자주 찾는 지역</div><div class="syn-sug">' + links + '</div>';
    }
    return h;
  }

  function results(q, max) {
    max = max || 20;
    if (!IDX) return '';
    const a = analyze(q);
    if (!a.toks.length) return '';
    const G = window.AGeo, gs = G ? G.state() : null;
    const hasLoc = !!(gs && gs.coords);
    const act = (G && hasLoc && gs.mode === 'near') ? G.active() : null;
    const nearOn = !!act;
    const H = [];
    let n = 0;
    const used = new Set();
    const sq = qFor(a);
    const regionLabel = a.regIdxs.slice(0, 3).map(i => REG[i].sigungu).join('·');
    const kwLabel = a.kws.map(k => k.k).join('·');
    const dongLabel = a.dongs.map(d => d.dong).join('·');

    const tog = locToggleHtml(hasLoc, nearOn, act);
    if (tog) H.push(tog);

    const card = (href, main, small, cls) => {
      if (used.has(href) || n >= max) return;
      used.add(href);
      H.push('<a class="syn-card' + (cls ? ' ' + cls : '') + '" href="' + esc(href) + '"><span>' + main + '</span><small>' + small + '</small></a>');
      n++;
    };

    /* 1) 지역(+과목·동네) — 예: "목포 수학" → 목포시 페이지에서 '수학'만 걸러 보기 */
    if (a.regIdxs.length) {
      const regs = a.regIdxs.slice();
      if (a.kws.length) regs.sort((x, y) => kwCnt(a.kws[0], y) - kwCnt(a.kws[0], x) || REG[y].n - REG[x].n);
      else if (a.dongs.length) {
        const want = new Set();
        a.dongs.forEach(d => d.hits.forEach(([i]) => want.add(i)));
        regs.sort((x, y) => (want.has(y) ? 1 : 0) - (want.has(x) ? 1 : 0) || REG[y].n - REG[x].n);
      } else regs.sort((x, y) => REG[y].n - REG[x].n);
      const startLen = H.length;
      H.push('<div class="syn-h"><span class="syn-tag">' + (nearOn ? '📍 내 주변' : '지역') + '</span><span>' + esc(regionLabel) + ' 좋은학원' + (a.kws.length ? ' <em>' + esc(kwLabel) + '</em>' : '') + '</span></div>');
      for (const i of regs) {
        const r = REG[i];
        const cnt = a.kws.length ? kwCnt(a.kws[0], i) : r.n;
        if (a.kws.length && cnt === 0) continue;
        const href = '/region/' + r.slug + '.html' + (sq ? '?q=' + encodeURIComponent(sq) : '');
        const main = '<b>' + esc(r.sigungu) + '</b>' + (a.kws.length ? ' · ' + esc(kwLabel) + ' ' + cnt.toLocaleString('ko-KR') + '곳' : ' 좋은학원 ' + r.n.toLocaleString('ko-KR') + '곳');
        const small = esc(r.sido) + ' \u00b7 ' + (a.kws.length ? cnt.toLocaleString('ko-KR') + '곳' : r.n.toLocaleString('ko-KR') + '곳') + ' \u2192';
        card(href, main, small, 'care-near');
        if (n >= 8 && a.regIdxs.length > 8) break;
      }
      if (n) {
        if (a.regIdxs.length > 8) H.push('<div class="syn-msg">' + esc(a.regToks.join('·')) + ' 지역이 ' + a.regIdxs.length + '곳 있어요. 위 결과를 누르거나 홈의 지역 목록에서 골라 보세요.</div>');
        return H.join('');
      }
      H.length = startLen;
    }

    /* 2) 동네(읍·면·동) — 예: "옥암동" → 목포시 페이지에서 '옥암동'만 걸러 보기 */
    if (a.dongs.length) {
      const items = [];
      a.dongs.forEach(d => {
        d.hits.forEach(([i, c]) => items.push({ i: i, c: c, dong: d.dong }));
      });
      items.sort((x, y) => {
        const nx = nearOn && act.set.has(REG[x.i].slug) ? 1 : 0;
        const ny = nearOn && act.set.has(REG[y.i].slug) ? 1 : 0;
        return ny - nx || y.c - x.c;
      });
      H.push('<div class="syn-h"><span class="syn-tag">' + (nearOn && items.some(x => act.set.has(REG[x.i].slug)) ? '📍 내 주변' : '동네') + '</span><span>' + esc(dongLabel) + ' 일대 학원</span></div>');
      let shown = 0;
      for (const it of items) {
        if (shown >= 4) break;
        const r = REG[it.i];
        const href = '/region/' + r.slug + '.html?q=' + encodeURIComponent(sq || it.dong);
        const main = '<b>' + esc(it.dong) + '</b> · ' + (a.kws.length ? esc(kwLabel) + ' 검색' : '학원 ' + it.c.toLocaleString('ko-KR') + '곳');
        const small = esc(r.sido) + ' ' + esc(r.sigungu) + ' \u00b7 ' + it.c.toLocaleString('ko-KR') + '곳 \u2192';
        card(href, main, small, 'care-near');
        shown++;
      }
      if (n) return H.join('');
    }

    /* 3) 과목 키워드 — 현재 위치 우선 + 전국 상위 지역 */
    if (a.kws.length) {
      const kw = a.kws[0];
      let nearHit = 0;
      if (nearOn) {
        const picks = act.picks.slice().sort((x, y) => kwCnt(kw, regIdxBySlug(y.slug)) - kwCnt(kw, regIdxBySlug(x.slug)));
        H.push('<div class="syn-h"><span class="syn-tag">📍 내 주변</span><span>' + esc(act.primary.sigungu) + ' \u00b7 ' + esc(kw.k) + ' 학원 <em>가까운 순</em></span></div>');
        for (const p of picks) {
          const i = regIdxBySlug(p.slug);
          const cnt = kwCnt(kw, i);
          if (!cnt) continue;
          card('/region/' + p.slug + '.html?q=' + encodeURIComponent(kw.k),
            '<b>' + esc(p.sigungu) + '</b> · ' + esc(kw.k) + ' 학원 ' + cnt.toLocaleString('ko-KR') + '곳',
            '📍 ' + p.d.toFixed(1) + 'km \u00b7 가까운 순 \u2192', 'care-near');
          nearHit++;
        }
        if (!nearHit) {
          H.push('<div class="syn-msg">📍 ' + esc(act.primary.sigungu) + ' 주변에는 \'' + esc(kw.k) + '\' 학원이 없어 전국 결과를 보여드려요.</div>');
        } else {
          H.push('<div class="syn-sep"></div>');
        }
      }
      const nearSet = nearOn ? new Set(act.picks.map(p => regIdxBySlug(p.slug))) : null;
      const top = kw.by.slice().sort((x, y) => y[1] - x[1]).filter(([i]) => !nearSet || !nearSet.has(i));
      H.push('<div class="syn-h2">전국 ' + esc(kw.k) + ' 학원 <b>' + kw.total.toLocaleString('ko-KR') + '곳</b>' + (nearOn ? ' <span class="syn-note">지역별 \u00b7 많은 순</span>' : ' <span class="syn-note">지역을 누르면 ' + esc(kw.k) + '만 걸러 보여드려요</span>') + '</div>');
      let shown = 0;
      for (const [i, c] of top) {
        if (shown >= (nearOn ? 6 : 10)) break;
        const r = REG[i];
        card('/region/' + r.slug + '.html?q=' + encodeURIComponent(kw.k),
          '<b>' + esc(r.sigungu) + '</b> · ' + esc(kw.k) + ' ' + c.toLocaleString('ko-KR') + '곳',
          esc(r.sido) + ' \u2192');
        shown++;
      }
      if (n) return H.join('');
    }

    /* 4) 일반 검색어(학원명 등 사전에 없는 말) — 내 위치 지역에서 바로 검색 */
    const raw = a.toks.filter(t => !a.regToks.includes(t)).join(' ') || q.trim();
    if (raw) {
      if (nearOn) {
        const pi = regIdxBySlug(act.primary.slug);
        H.push('<div class="syn-h"><span class="syn-tag">📍 내 주변</span><span>' + esc(act.primary.sigungu) + '에서 \'' + esc(raw) + '\' 찾기</span></div>');
        card('/region/' + act.primary.slug + '.html?q=' + encodeURIComponent(raw),
          '<b>' + esc(act.primary.sigungu) + '</b>에서 \'' + esc(raw) + '\' 검색',
          '전체 ' + (pi >= 0 ? REG[pi].n.toLocaleString('ko-KR') : '') + '곳 중 찾기 \u2192', 'care-near');
        for (const p of act.picks.slice(1)) {
          card('/region/' + p.slug + '.html?q=' + encodeURIComponent(raw),
            '<b>' + esc(p.sigungu) + '</b>에서 \'' + esc(raw) + '\' 검색', '가까운 지역 \u2192');
        }
      } else {
        H.push('<div class="syn-msg">\'' + esc(raw) + '\' 검색은 지역을 골라야 정확해요. 📍 내 위치 기준을 누르면 가까운 시·군·구에서 바로 찾아드려요. 예) 목포 ' + esc(raw) + '</div>');
      }
    }

    if (!n) {
      H.push('<div class="empty"><span class="empty-ic" aria-hidden="true">🔍</span><b>검색 결과가 없습니다</b><small>과목과 지역을 함께 적으면 더 정확해요. 예) 목포 수학</small></div>');
      H.push(suggest());
    } else if (!hasLoc) {
      H.push('<div class="syn-sep"></div><div class="syn-msg">📍 내 위치 기준을 켜면 가까운 시·군·구 결과를 먼저 보여드려요.</div>');
    }
    return H.join('');
  }

  window.ASearch = { load: load, results: results, suggest: suggest, analyze: analyze, regionBySlug: s => { const i = regIdxBySlug(s); return i >= 0 ? Object.assign({ idx: i }, REG[i]) : null; }, kwCount: (k, idx) => (IDX && KW && KW[k]) ? kwCnt(KW[k], idx) : 0 };

  /* ================================================================
     AHub — 학교·유치원·도서관·체육·돌봄 통합 검색 (search_hub.json)
     ================================================================ */
  (function () {
    if (window.AHub) return;
    const TAB = {
      dolbom: { name: '돌봄·아동센터', icon: '🧸', path: '/care/', short: '돌봄' },
      schools: { name: '학교·급식·학사', icon: '🏫', path: '/schools/', short: '학교' },
      kids: { name: '유치원', icon: '🌱', path: '/kids/', short: '유치원' },
      library: { name: '도서관·열람실', icon: '📚', path: '/library/', short: '도서관' },
      care: { name: '체육시설', icon: '⚽', path: '/care-sports/', short: '체육' }
    };
    let HUB = null, loading = null, RMAP = null, KW = null, KW_KEYS = null;
    function prep() {
      RMAP = {}; KW = {};
      HUB.regions.forEach((r, i) => {
        const add = (k) => { if (!k) return; (RMAP[k] = RMAP[k] || []).push(i); };
        add(r.sigungu); if (r.sigungu.length >= 3) add(r.sigungu.slice(0, -1));
        add(r.sido); if (SIDO_SHORT[r.sido]) add(SIDO_SHORT[r.sido]);
      });
      Object.keys(RMAP).forEach(k => { RMAP[k] = RMAP[k].filter((v, i, a) => a.indexOf(v) === i); });
      KW_KEYS = HUB.kw.map(x => x.k);
      HUB.kw.forEach(x => { x._m = {}; x.by.forEach(([i, c]) => { x._m[i] = c; }); KW[x.k] = x; });
    }
    function load() {
      if (HUB) return Promise.resolve();
      if (!loading) {
        loading = fetch('/data/search_hub.json').then(r => r.ok ? r.json() : Promise.reject()).then(d => { HUB = d; prep(); })
          .catch(() => { HUB = { regions: [], kw: [], names: {} }; prep(); });
      }
      return loading;
    }
    const PARTS = ['에서', '에게', '으로', '부터', '까지', '처럼', '보다', '하고', '이랑', '에는', '에도', '이요', '까진', '랑', '요', '을', '를', '이', '가', '은', '는', '도', '에', '의', '만', '와', '과', '로', '쯤', '서'];
    function stems(t) {
      const out = [t]; let s = t;
      for (let k = 0; k < 2; k++) {
        const p = PARTS.find(x => s.length > x.length && s.endsWith(x));
        if (!p) break;
        s = s.slice(0, -p.length);
        if (out.indexOf(s) < 0) out.push(s);
      }
      return out;
    }
    function findRegion(t) { for (const c of stems(t)) if (RMAP[c]) return RMAP[c]; return null; }
    function findKw(t) {
      for (const c of stems(t)) if (KW[c]) return KW[c];
      // 부분어 매칭은 키워드의 앞부분일 때만 — '수학'이 '특수학교' 안에 우연히 들어 있어도 잡지 않는다
      for (const c of stems(t)) { if (c.length < 2) continue; for (const k of KW_KEYS) { if (k.indexOf(c) === 0 || c.indexOf(k) >= 0) return KW[k]; } }
      return null;
    }
    function nearAct() {
      const G = window.AGeo; if (!G) return null;
      const gs = G.state(); if (!(gs.coords && gs.mode === 'near')) return null;
      return G.active();
    }
    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
    function link(tab, slug, q) { return TAB[tab].path + slug + '.html' + (q ? '?q=' + encodeURIComponent(q) : ''); }
    function linkDetail(tab, slug, q, id) {
      if (id !== undefined && id !== null && id !== '') return TAB[tab].path + slug + '.html#' + encodeURIComponent(String(id));
      return link(tab, slug, q);
    }

    function results(q, max) {
      if (!HUB || !HUB.regions.length) return '';
      max = max || 8;
      const toks = String(q || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
      if (!toks.length) return '';
      const regs = [], kws = [], plain = [];
      for (const t of toks) {
        const rh = findRegion(t);
        if (rh) { rh.forEach(i => { if (regs.indexOf(i) < 0) regs.push(i); }); continue; }
        const kw = findKw(t);
        if (kw) { kws.push(kw); continue; }
        plain.push(t);
      }
      const near = nearAct();
      const nearSet = near ? new Set(near.picks.map(p => p.slug)) : null;
      const regionOf = i => HUB.regions[i];
      const H = []; let n = 0;

      /* 1) 키워드 (+지역) */
      if (kws.length) {
        const kw = kws[0], tab = kw.t;
        let idxs = kw.by.map(([i]) => i);
        if (regs.length) idxs = idxs.filter(i => regs.indexOf(i) >= 0);
        idxs.sort((a, b) => ((nearSet && nearSet.has(regionOf(b).slug)) ? 1 : 0) - ((nearSet && nearSet.has(regionOf(a).slug)) ? 1 : 0) || (kw._m[b] || 0) - (kw._m[a] || 0));
        H.push('<div class="syn-h"><span class="syn-tag">' + (nearSet ? '📍 내 주변' : TAB[tab].short) + '</span><span>' + esc(kw.k) + ' · ' + esc(TAB[tab].name) + ' <em>' + kw.total.toLocaleString('ko-KR') + '곳</em></span></div>');
        for (const i of idxs.slice(0, 6)) {
          const r = regionOf(i), c = kw._m[i] || 0;
          H.push('<a class="syn-card' + ((nearSet && nearSet.has(r.slug)) ? ' care-near' : '') + '" href="' + link(tab, r.slug, kw.k) + '"><span><b>' + esc(r.sigungu) + '</b> · ' + esc(kw.k) + ' ' + c.toLocaleString('ko-KR') + '곳</span><small>' + esc(r.sido) + ' →</small></a>');
          n++;
        }
        if (n) return H.join('');
      }

      /* 2) 지역 (+일반어) — 탭별 바로가기 */
      if (regs.length) {
        const idxs = regs.slice().sort((a, b) => ((nearSet && nearSet.has(regionOf(b).slug)) ? 1 : 0) - ((nearSet && nearSet.has(regionOf(a).slug)) ? 1 : 0)
          || (HUB.regions[b].a + HUB.regions[b].s + HUB.regions[b].k + HUB.regions[b].l + HUB.regions[b].c + (HUB.regions[b].d || 0)) - (HUB.regions[a].a + HUB.regions[a].s + HUB.regions[a].k + HUB.regions[a].l + HUB.regions[a].c + (HUB.regions[a].d || 0)));
        const q2 = plain.join(' ').trim();
        const qs = q2 ? '?q=' + encodeURIComponent(q2) : '';
        for (const i of idxs.slice(0, regs.length > 1 ? 2 : 1)) {
          const r = regionOf(i);
          H.push('<div class="syn-h"><span class="syn-tag">' + ((nearSet && nearSet.has(r.slug)) ? '📍 내 주변' : '지역') + '</span><span>' + esc(r.sigungu) + ' — 탭별로 보기</span></div>');
          if (r.d) H.push('<a class="syn-card" href="' + TAB.dolbom.path + r.slug + '.html' + qs + '"><span>🧸 <b>' + esc(r.sigungu) + '</b> 돌봄·아동센터 <b>' + r.d.toLocaleString('ko-KR') + '곳</b></span><small>지역아동센터·초등돌봄·틈새돌봄 →</small></a>');
          if (r.s) H.push('<a class="syn-card" href="' + TAB.schools.path + r.slug + '.html' + qs + '"><span>🏫 <b>' + esc(r.sigungu) + '</b> 학교 <b>' + r.s.toLocaleString('ko-KR') + '곳</b></span><small>급식·학사 →</small></a>');
          if (r.k) H.push('<a class="syn-card" href="' + TAB.kids.path + r.slug + '.html' + qs + '"><span>🌱 <b>' + esc(r.sigungu) + '</b> 유치원 <b>' + r.k.toLocaleString('ko-KR') + '곳</b></span><small>정원·원아 →</small></a>');
          if (r.l) H.push('<a class="syn-card" href="' + TAB.library.path + r.slug + '.html' + qs + '"><span>📚 <b>' + esc(r.sigungu) + '</b> 도서관 <b>' + r.l.toLocaleString('ko-KR') + '곳</b></span><small>열람실 →</small></a>');
          if (r.c) H.push('<a class="syn-card" href="' + TAB.care.path + r.slug + '.html' + qs + '"><span>⚽ <b>' + esc(r.sigungu) + '</b> 체육시설 <b>' + r.c.toLocaleString('ko-KR') + '곳</b></span><small>태권도·수영 →</small></a>');
          n++;
        }
        if (n) return H.join('');
      }

      /* 3) 이름 검색 — 학교·유치원·도서관 */
      if (plain.length) {
        const needle = plain.join(' ');
        const hits = [];
        for (const tab of ['dolbom', 'schools', 'kids', 'library']) {
          const arr = (HUB.names && HUB.names[tab]) || [];
          for (const row of arr) {
            const nm = row[0], idx = row[1], id = row[2];
            if (nm && nm.toLowerCase().indexOf(needle) >= 0) {
              hits.push({ tab, nm, idx, id });
              if (hits.length >= 80) break;
            }
          }
        }
        if (hits.length) {
          hits.sort((a, b) => (a.nm.toLowerCase().startsWith(needle) ? -1 : 0) - (b.nm.toLowerCase().startsWith(needle) ? -1 : 0) || a.nm.length - b.nm.length);
          H.push('<div class="syn-h2">이름으로 찾기 <b>' + hits.length.toLocaleString('ko-KR') + '곳</b><span class="syn-note">돌봄·학교·유치원·도서관</span></div>');
          for (const h of hits.slice(0, 6)) {
            const r = regionOf(h.idx);
            // 이름 결과는 해당 시·군·구 페이지의 상세 모달(#id)로 바로 연결한다
            H.push('<a class="syn-card syn-name-hit" href="' + linkDetail(h.tab, r.slug, h.nm, h.id) + '"><span>' + TAB[h.tab].icon + ' <b>' + esc(h.nm) + '</b></span><small>' + esc(r.sido) + ' ' + esc(r.sigungu) + ' →</small></a>');
            n++;
          }
          if (n) return H.join('');
        }
      }
      return '';
    }

    function suggest() {
      if (!HUB || !HUB.regions.length) return '';
      const near = nearAct();
      const H = [];
      if (near) {
        const r = near.primary;
        H.push('<div class="sug-h">📍 ' + esc(r.sigungu) + ' 내 주변 바로가기</div><div class="syn-sug">' +
          '<a class="sug near" href="/care/' + esc(r.slug) + '.html">🧸 돌봄·아동센터</a>' +
          '<a class="sug near" href="/schools/' + esc(r.slug) + '.html">🏫 ' + esc(r.sigungu) + ' 학교</a>' +
          '<a class="sug near" href="/kids/' + esc(r.slug) + '.html">🌱 유치원</a>' +
          '<a class="sug near" href="/library/' + esc(r.slug) + '.html">📚 도서관</a>' +
          '<a class="sug near" href="/care-sports/' + esc(r.slug) + '.html">⚽ 체육시설</a></div>');
      }
      H.push('<div class="sug-h">🧸 돌봄·아동센터로 찾기</div><div class="syn-sug">' +
        ['초등돌봄교실', '틈새돌봄', '지역아동센터', '공동육아나눔터', '아이돌봄', '청소년수련시설'].map(k => '<a class="sug" href="/?q=' + encodeURIComponent(k) + '">' + esc(k) + '</a>').join('') + '</div>');
      H.push('<div class="sug-h">🏫 학교·급식·학사로 찾기</div><div class="syn-sug">' +
        ['초등학교', '중학교', '고등학교', '급식', '학사일정'].map(k => '<a class="sug" href="/?q=' + encodeURIComponent(k) + '">' + esc(k) + '</a>').join('') + '</div>');
      H.push('<div class="sug-h">🌱 📚 ⚽ 다른 탭으로 찾기</div><div class="syn-sug">' +
        ['유치원', '공립유치원', '도서관', '공공도서관', '작은도서관', '태권도', '수영', '체육시설'].map(k => '<a class="sug" href="/?q=' + encodeURIComponent(k) + '">' + esc(k) + '</a>').join('') + '</div>');
      return H.join('');
    }

    window.AHub = { load: load, results: results, suggest: suggest };
  })();

})();
