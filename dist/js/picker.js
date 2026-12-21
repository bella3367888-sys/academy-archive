/* 우리동네좋은학원 커스텀 셀렉트 피커 (APicker)
   - 모든 <select> 를 시각적으로 숨기고(값·change 이벤트·테스트 호환 유지) 깔끔한 버튼으로 교체한다.
   - 버튼을 누르면 흰색 바텀시트(모바일 ≤640px 하단 밀착) / 모달(데스크톱) 이 열려 항목을 고른다.
   - AInstant 즉시 목록처럼 나중에 DOM 에 들어오는 <select> 도 MutationObserver 로 자동 교체.
   - 기존 코드가 sortEl.value = 'dist' 처럼 값을 바꾸거나 change 이벤트를 쏘면 버튼 글씨도 따라 바뀐다. */
(function () {
  if (window.APicker) return;

  var SHEET_ID = 'apickSheet';
  // 정렬 옵션별 아이콘·설명 (모르는 값은 옵션 글씨 앞 이모지 또는 • 로 대체)
  var ICON_BY_VAL = {
    price_asc: '💰', price_desc: '💰', name: '🔤', cap: '👥', dist: '📍',
    meal: '🍚', sched: '📅', pp: '🧒', fill: '📊', seat: '🪑', book: '📚', cctv: '📹'
  };
  var SUB_BY_VAL = {
    price_asc: '교습비가 낮은 곳부터 보여드려요',
    price_desc: '교습비가 높은 곳부터 보여드려요',
    name: '이름 가나다순으로 보여드려요',
    cap: '정원이 많은 곳부터 보여드려요',
    dist: '내 위치에서 가까운 곳부터 보여드려요',
    meal: '오늘 급식 식단이 있는 학교를 먼저 보여드려요',
    sched: '학사일정이 많은 학교부터 보여드려요',
    pp: '원아가 많은 곳부터 보여드려요',
    fill: '충원율이 높은 곳부터 보여드려요',
    seat: '열람석이 많은 곳부터 보여드려요',
    book: '장서가 많은 곳부터 보여드려요',
    cctv: 'CCTV가 많이 설치된 곳부터 보여드려요'
  };

  var OPEN = false, CUR = null, LAST_FOCUS = null;
  var SHEET = null, LIST = null, TITLE = null, NOTE = null;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function rawText(o) { return String((o && (o.textContent || o.text)) || '').replace(/\s+/g, ' ').trim(); }
  function leadEmoji(t) {
    var m = String(t || '').match(/^[^\w가-힣ㄱ-ㅎㅏ-ㅣ]+\s*/);
    if (!m) return '';
    var s = m[0].trim();
    return s && s.length <= 4 ? s : '';
  }
  function cleanText(t) {
    var s = String(t || '').replace(/^[^\w가-힣ㄱ-ㅎㅏ-ㅣ]+\s*/, '').replace(/\s+/g, ' ').trim();
    return s || String(t || '').trim();
  }
  function labelOf(sel) {
    var t = (sel.getAttribute('aria-label') || '').trim();
    if (!t && sel.id) {
      var l = document.querySelector('label[for="' + sel.id + '"]');
      if (l) t = (l.textContent || '').trim();
    }
    if (!t) t = (sel.getAttribute('title') || '').trim();
    return t || '선택';
  }
  function titleOf(sel) {
    var lab = labelOf(sel);
    if (lab.indexOf('정렬') >= 0) return '정렬 방식 고르기';
    return lab + ' 고르기';
  }

  /* ---------------- 버튼 동기화 ---------------- */
  function sync(sel) {
    var a = sel && sel.__apick;
    if (!a) return;
    var opt = sel.options[sel.selectedIndex] || null;
    var raw = opt ? rawText(opt) : '';
    var val = opt ? cleanText(raw) : '선택';
    var lab = labelOf(sel);
    a.ic.textContent = opt ? (ICON_BY_VAL[opt.value] || leadEmoji(raw) || '•') : '•';
    a.lab.textContent = lab;
    a.val.textContent = val;
    a.btn.disabled = !!sel.disabled;
    a.btn.setAttribute('aria-label', lab + ': ' + val + ' · 변경');
  }

  function patchValue(sel) {
    try {
      var desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
      if (!desc || !desc.get || !desc.set) return;
      Object.defineProperty(sel, 'value', {
        configurable: true,
        get: function () { return desc.get.call(this); },
        set: function (v) { desc.set.call(this, v); sync(this); }
      });
    } catch (e) { }
  }

  /* ---------------- 네이티브 select 교체 ---------------- */
  function enhance(sel) {
    if (!sel || sel.tagName !== 'SELECT' || sel.__apick) return;
    if (!sel.parentNode) return;
    sel.classList.add('apick-native');
    sel.setAttribute('tabindex', '-1');
    sel.setAttribute('aria-hidden', 'true');
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'apick-btn';
    if (sel.id) btn.setAttribute('data-apick-btn', sel.id);
    btn.setAttribute('aria-haspopup', 'dialog');
    btn.setAttribute('aria-controls', SHEET_ID);
    btn.innerHTML = '<span class="apick-ic" aria-hidden="true"></span>' +
      '<span class="apick-tx"><span class="apick-lab"></span><b class="apick-val"></b></span>' +
      '<span class="apick-arrow" aria-hidden="true">▾</span>';
    sel.parentNode.insertBefore(btn, sel);
    sel.__apick = {
      btn: btn,
      ic: btn.querySelector('.apick-ic'),
      lab: btn.querySelector('.apick-lab'),
      val: btn.querySelector('.apick-val')
    };
    patchValue(sel);
    sync(sel);
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      open(sel, btn);
    });
    sel.addEventListener('change', function () { sync(sel); }, true);
    try {
      var so = new MutationObserver(function () { sync(sel); });
      so.observe(sel, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['disabled'] });
    } catch (e) { }
  }

  function enhanceAll(root) {
    var scope = root && root.querySelectorAll ? root : document;
    var list = scope.querySelectorAll('select');
    for (var i = 0; i < list.length; i++) enhance(list[i]);
  }

  /* ---------------- 시트(모달/바텀시트) ---------------- */
  function ensureSheet() {
    if (SHEET) return;
    SHEET = document.createElement('div');
    SHEET.className = 'cmodal apick-modal';
    SHEET.id = SHEET_ID;
    SHEET.hidden = true;
    SHEET.setAttribute('role', 'dialog');
    SHEET.setAttribute('aria-modal', 'true');
    SHEET.setAttribute('aria-labelledby', 'apickTitle');
    SHEET.innerHTML = '<div class="cmodal-bg" data-apick-close></div>' +
      '<div class="cmodal-panel apick-panel">' +
      '<div class="apick-grip" aria-hidden="true"></div>' +
      '<div class="cmodal-head apick-head"><h3 id="apickTitle"></h3>' +
      '<button type="button" class="cmodal-x" data-apick-close aria-label="닫기">✕</button></div>' +
      '<p class="apick-note" id="apickNote"></p>' +
      '<div class="apick-list" id="apickList" role="listbox"></div>' +
      '</div>';
    document.body.appendChild(SHEET);
    TITLE = SHEET.querySelector('#apickTitle');
    NOTE = SHEET.querySelector('#apickNote');
    LIST = SHEET.querySelector('#apickList');
    SHEET.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('[data-apick-close]')) { e.preventDefault(); close(); return; }
      var it = e.target.closest ? e.target.closest('[data-apick-idx]') : null;
      if (it && !it.disabled) choose(parseInt(it.getAttribute('data-apick-idx'), 10));
    });
  }

  function renderList(sel) {
    var html = '';
    for (var i = 0; i < sel.options.length; i++) {
      var o = sel.options[i];
      var raw = rawText(o);
      var val = o.value;
      var ic = ICON_BY_VAL[val] || leadEmoji(raw) || '•';
      var sub = SUB_BY_VAL[val] || '';
      var on = i === sel.selectedIndex;
      html += '<button type="button" class="apick-item' + (on ? ' on' : '') + '" role="option" aria-selected="' + (on ? 'true' : 'false') + '"' +
        ' data-apick-idx="' + i + '"' + (o.disabled ? ' disabled' : '') + '>' +
        '<span class="apick-item-ic" aria-hidden="true">' + esc(ic) + '</span>' +
        '<span class="apick-item-main"><b class="apick-item-name">' + esc(cleanText(raw)) + '</b>' +
        (sub ? '<span class="apick-item-sub">' + esc(sub) + '</span>' : '') + '</span>' +
        '<span class="apick-check" aria-hidden="true">✓</span></button>';
    }
    LIST.innerHTML = html;
  }

  function open(sel, btn) {
    if (!sel || sel.disabled) return;
    ensureSheet();
    CUR = sel;
    LAST_FOCUS = btn || document.activeElement;
    var lab = labelOf(sel);
    TITLE.textContent = titleOf(sel);
    NOTE.textContent = lab.indexOf('정렬') >= 0 ? '고르면 목록이 바로 정렬돼요.' : '고르면 바로 적용돼요.';
    LIST.setAttribute('aria-label', titleOf(sel));
    renderList(sel);
    SHEET.hidden = false;
    OPEN = true;
    document.body.classList.add('modal-open');
    setTimeout(function () {
      try {
        var on = LIST.querySelector('.apick-item.on') || LIST.querySelector('.apick-item');
        if (on) on.focus({ preventScroll: true });
      } catch (e) { }
    }, 40);
  }

  function close() {
    if (!OPEN || !SHEET) return;
    SHEET.hidden = true;
    OPEN = false;
    CUR = null;
    if (!document.querySelector('.cmodal:not([hidden])') && !document.querySelector('dialog[open]')) {
      document.body.classList.remove('modal-open');
    }
    var lf = LAST_FOCUS;
    LAST_FOCUS = null;
    if (lf && lf.focus) { try { lf.focus({ preventScroll: true }); } catch (e) { } }
  }

  function choose(idx) {
    if (!CUR || isNaN(idx) || idx < 0 || idx >= CUR.options.length) return;
    if (CUR.options[idx].disabled) return;
    var sel = CUR;
    sel.selectedIndex = idx;
    sync(sel);
    try { sel.dispatchEvent(new Event('change', { bubbles: true })); } catch (e) { }
    close();
  }

  function focusItems() {
    if (!LIST) return [];
    return Array.prototype.slice.call(LIST.querySelectorAll('.apick-item:not(:disabled)'));
  }
  function moveFocus(dir) {
    var items = focusItems();
    if (!items.length) return;
    var i = items.indexOf(document.activeElement);
    var n = i < 0 ? (dir > 0 ? 0 : items.length - 1) : (i + dir + items.length) % items.length;
    try { items[n].focus({ preventScroll: false }); } catch (e) { }
  }
  function trapTab(e) {
    var x = SHEET.querySelector('.cmodal-x');
    var f = [x].concat(focusItems());
    if (!f.length) return;
    var first = f[0], last = f[f.length - 1];
    var i = f.indexOf(document.activeElement);
    if (e.shiftKey) { if (i <= 0) { e.preventDefault(); try { last.focus(); } catch (err) { } } }
    else if (i === -1 || i === f.length - 1) { e.preventDefault(); try { first.focus(); } catch (err) { } }
  }

  document.addEventListener('keydown', function (e) {
    if (!OPEN) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); moveFocus(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); moveFocus(-1); }
    else if (e.key === 'Home') { e.preventDefault(); var it = focusItems(); if (it.length) it[0].focus(); }
    else if (e.key === 'End') { e.preventDefault(); var it2 = focusItems(); if (it2.length) it2[it2.length - 1].focus(); }
    else if (e.key === 'Tab') { trapTab(e); }
  }, true);

  /* ---------------- 늦게 들어오는 select(AInstant 즉시 목록) 자동 교체 ---------------- */
  function observe() {
    if (!window.MutationObserver) return;
    var mo = new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        var added = muts[i].addedNodes;
        for (var j = 0; j < added.length; j++) {
          var n = added[j];
          if (n.nodeType !== 1) continue;
          if (n.tagName === 'SELECT') enhance(n);
          else if (n.querySelector) {
            if (n.querySelector('select')) enhanceAll(n);
          }
        }
      }
    });
    var start = function () {
      if (document.documentElement) mo.observe(document.documentElement, { childList: true, subtree: true });
    };
    if (document.documentElement) start();
    else document.addEventListener('DOMContentLoaded', start);
  }

  window.APicker = {
    enhance: enhance, enhanceAll: enhanceAll, sync: sync, open: open, close: close,
    isOpen: function () { return OPEN; }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { enhanceAll(); });
  } else {
    enhanceAll();
  }
  observe();
})();
