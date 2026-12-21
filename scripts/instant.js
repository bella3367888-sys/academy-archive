/* 우리동네좋은학원 즉시 목록 모듈 (AInstant)
   - 내 위치 기준(AGeo near)이면 허브(/library/ · /schools/ · /kids/ · /care/ · /safety/ · /care-sports/)와
     홈(/)에서 '📍 목포시 도서관 25곳 →' 버튼만 띄우지 않고, 해당 시·군·구의 실제 목록을
     그 자리에서 바로 펼쳐 보여 준다.
   - 시·군·구 페이지(#main)의 목록 마크업과 스크립트를 그대로 가져와 실행하므로
     필터·정렬·찜·비교·상세 모달이 지역 페이지와 똑같이 동작한다.
   - 위치가 없거나 '전국 보기 전환'(mode=nation)이면 숨고, 기존 시·군·구 선택 그리드가 먼저 보인다. */
(function () {
  if (window.AInstant) return;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function regionUrl(base, slug) { return base + encodeURIComponent(slug) + '.html'; }

  var SKEL = '<div class="instant-loading" aria-hidden="true">' +
    '<div class="skcard"><span class="skl w30"></span><span class="skl thick w75"></span><span class="skl w60"></span><span class="skl w90"></span></div>' +
    '<div class="skcard"><span class="skl w30"></span><span class="skl thick w75"></span><span class="skl w60"></span><span class="skl w90"></span></div>' +
    '<div class="skcard"><span class="skl w30"></span><span class="skl thick w75"></span><span class="skl w60"></span><span class="skl w90"></span></div>' +
    '</div>';

  function remapIds(box, idMap) {
    if (!idMap) return;
    var inv = {};
    Object.keys(idMap).forEach(function (from) { inv[from] = idMap[from]; });
    Array.prototype.forEach.call(box.querySelectorAll('[id]'), function (el) {
      var id = el.id;
      if (inv[id]) el.id = inv[id];
    });
    Array.prototype.forEach.call(box.querySelectorAll('[data-clear]'), function (el) {
      var v = el.getAttribute('data-clear');
      if (inv[v]) el.setAttribute('data-clear', inv[v]);
    });
    Array.prototype.forEach.call(box.querySelectorAll('label[for]'), function (el) {
      var v = el.getAttribute('for');
      if (inv[v]) el.setAttribute('for', inv[v]);
    });
  }

  function extract(html, base, slug, cfg) {
    var doc = new DOMParser().parseFromString(html, 'text/html');
    var main = doc.getElementById('main');
    if (!main) return null;
    var box = document.createElement('div');
    box.className = 'instant-inner';
    var scripts = [];
    var target = JSON.stringify(base + slug + '.html') + '+"#"';
    var skip = cfg.skip || ['region-head', 'kpis'];
    Array.prototype.forEach.call(main.children, function (ch) {
      if (ch.tagName === 'SCRIPT') {
        var src = ch.textContent || '';
        src = src.split('location.pathname+"#"').join(target);
        if (cfg.idMap) {
          Object.keys(cfg.idMap).forEach(function (from) {
            var to = cfg.idMap[from];
            src = src.split('"#' + from + '"').join('"#' + to + '"')
                     .split("'#" + from + "'").join("'#" + to + "'");
          });
        }
        scripts.push(src);
        return;
      }
      if (ch.tagName === 'NAV' && (ch.classList.contains('crumb') || ch.classList.contains('mnav'))) return;
      if (ch.tagName === 'FOOTER') return;
      for (var i = 0; i < skip.length; i++) {
        if (ch.classList && ch.classList.contains(skip[i])) return;
      }
      box.appendChild(document.importNode(ch, true));
    });
    remapIds(box, cfg.idMap);
    return { box: box, scripts: scripts };
  }

  function bind(cfg) {
    cfg = cfg || {};
    if (cfg._bound) return;
    cfg._bound = true;
    var nearEl = document.getElementById(cfg.nearId || 'nearHome');
    var instEl = document.getElementById(cfg.instId || 'instantList');
    if (!nearEl || !instEl) return;
    var loaded = null, loading = null, idxCache = null;

    function getActive() {
      var G = window.AGeo;
      if (!G) return null;
      var gs = G.state();
      return (gs.coords && gs.mode === 'near') ? G.active() : null;
    }
    function hideAll() {
      nearEl.hidden = true; nearEl.innerHTML = '';
      instEl.hidden = true;
    }
    function loadIndex(cb) {
      if (idxCache) return cb(idxCache);
      fetch(cfg.index).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function (d) { idxCache = d; cb(d); }).catch(function () { cb(null); });
    }
    function renderBanner(a, rowBy) {
      var p = a.primary;
      var row = rowBy[p.slug] || {};
      var n0 = Number(row.n != null ? row.n : (p.n || 0));
      if (cfg.banner) { nearEl.innerHTML = cfg.banner(p, row, a, n0, rowBy); return; }
      var links = '<a class="nearlink on" href="' + esc(regionUrl(cfg.base, p.slug)) + '"><b>' + esc(p.sigungu) + ' ' + esc(cfg.label || '') + '</b> <span>' + n0.toLocaleString('ko-KR') + '곳 →</span></a>';
      if (cfg.bannerExtra) links += cfg.bannerExtra(p, row, a, n0, rowBy);
      a.picks.slice(1).forEach(function (q) {
        var nq = Number((rowBy[q.slug] && rowBy[q.slug].n) || 0);
        links += '<a class="nearlink" href="' + esc(regionUrl(cfg.base, q.slug)) + '">' + esc(q.sigungu) + ' <span>' + nq.toLocaleString('ko-KR') + '곳</span></a>';
      });
      links += '<a class="nearlink goto" href="#regions">다른 시·군·구 선택 ↓</a>';
      nearEl.innerHTML = '<div class="nearcard instant-banner"><div class="nearcard-h"><span aria-hidden="true">📍</span> 내 위치 기준 · <b>' + esc(p.sigungu) + ' ' + esc(cfg.name || '') + '</b> <span class="nmeta">' + n0.toLocaleString('ko-KR') + '곳 · 가까운 순 · ' + p.d.toFixed(1) + 'km</span></div><div class="nearlinks">' + links + '</div></div>';
    }
    function load(slug) {
      loading = slug;
      instEl.hidden = false;
      instEl.innerHTML = SKEL;
      var url = regionUrl(cfg.base, slug);
      fetch(url).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.text();
      }).then(function (html) {
        if (loading !== slug) return;
        var ex = extract(html, cfg.base, slug, cfg);
        if (!ex) throw new Error('main not found');
        instEl.innerHTML = '';
        instEl.appendChild(ex.box);
        ex.scripts.forEach(function (src) {
          var s = document.createElement('script');
          s.textContent = src;
          ex.box.appendChild(s);
        });
        loaded = slug; loading = null;
        var sortEl = document.getElementById('sort');
        if (sortEl && cfg.autoDist !== false) {
          var hasDist = false;
          for (var i = 0; i < sortEl.options.length; i++) if (sortEl.options[i].value === 'dist') hasDist = true;
          if (hasDist && window.AGeo && window.AGeo.coords()) {
            sortEl.value = 'dist';
            try { sortEl.dispatchEvent(new Event('change', { bubbles: true })); } catch (e) { }
          }
        }
      }).catch(function () {
        if (loading !== slug) return;
        loading = null;
        instEl.innerHTML = '<div class="card instant-error"><b>목록을 불러오지 못했습니다.</b> <span>잠시 후 다시 시도하거나 <a href="' + esc(url) + '">지역 페이지에서 보기 →</a></span></div>';
      });
    }
    function draw() {
      var a = getActive();
      if (!a) { hideAll(); return; }
      loadIndex(function (d) {
        var a2 = getActive();
        if (!a2) { hideAll(); return; }
        var rowBy = {};
        if (d && d.regions) d.regions.forEach(function (r) { rowBy[r.slug] = r; });
        renderBanner(a2, rowBy);
        nearEl.hidden = false;
        instEl.hidden = false;
        var slug = a2.primary.slug;
        if (loaded === slug) return;
        load(slug);
      });
    }
    window.addEventListener('ageo', draw);
    draw();
  }

  window.AInstant = { bind: bind, extract: extract };
})();
