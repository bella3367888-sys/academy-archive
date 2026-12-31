/* 우리동네좋은학원 공용 앱 모듈 — 5탭 통합 ★ 찜·상담 메모, ⚖️ 나란히 비교함(최대 4곳), 하단 비교 바, 모달, 토스트.
   모든 페이지에서 같은 localStorage 키를 쓴다.
     aa_fav_v2  = { ["type:id"]: { it: snapshot, note: string, ts: number } }
       type = academy | dolbom | schools | kids | library | care | safety  (다른 탭의 같은 id/이름과 충돌하지 않게 type+id 키)
       이전 학원 전용 키 aa_fav_v1 은 처음 읽을 때 aa_fav_v2 의 academy:* 로 자동 이전한다.
     aa_cmp_v1  = [ snapshot, ... ]  (학원 나란히 비교, 최대 4곳)
   snapshot = {id,name,cat,type,k,course,dong,addr,phone,cap,tmin,tmax,t,tsrc,status,realm,med,slug,label,meta,href} */
(function () {
  if (window.AStore) return;
  const FAV_KEY = 'aa_fav_v2', FAV_LEGACY_KEY = 'aa_fav_v1', CMP_KEY = 'aa_cmp_v1', MAX_CMP = 4;
  const FAV_TYPES = {
    academy: { label: '학원', icon: '🎓' },
    dolbom: { label: '돌봄·아동센터', icon: '🧸' },
    schools: { label: '학교', icon: '🏫' },
    kids: { label: '유치원', icon: '🌱' },
    library: { label: '도서관', icon: '📚' },
    care: { label: '체육시설', icon: '⚽' },
    safety: { label: '어린이보호구역', icon: '🚸' }
  };
  const FAV_TYPE_ORDER = ['academy', 'dolbom', 'schools', 'kids', 'library', 'care', 'safety'];
  const favType = t => FAV_TYPES[t] ? t : 'academy';
  const favKey = (type, id) => favType(type) + ':' + String(id == null ? '' : id);
  function pageType() {
    const p = location.pathname || '';
    if (p.indexOf('/schools/') === 0) return 'schools';
    if (p.indexOf('/kids/') === 0) return 'kids';
    if (p.indexOf('/library/') === 0) return 'library';
    if (p.indexOf('/care/') === 0) return 'dolbom';
    if (p.indexOf('/care-sports/') === 0) return 'care';
    if (p.indexOf('/safety/') === 0) return 'safety';
    return 'academy';
  }
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const won = n => Number(n || 0).toLocaleString('ko-KR') + '원';
  const CAT_CLASS = { '예체능': 'cat-art', '입시·보습': 'cat-study', '외국어·국제화': 'cat-lang', '영어·수학': 'cat-math', '직업·자격': 'cat-job', '코딩·컴퓨터': 'cat-it', '기타': 'cat-etc' };
  const catClass = c => CAT_CLASS[c] || 'cat-etc';
  const listeners = [];

  function readJSON(key, fallback) {
    try { const s = localStorage.getItem(key); if (s) return JSON.parse(s); } catch (e) { }
    return fallback;
  }
  function writeJSON(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) { }
  }
  function medianOf(list) {
    const f = (list || []).map(x => Number(x && x[1]) || 0).filter(v => v > 0).sort((a, b) => a - b);
    if (!f.length) return 0;
    const m = Math.floor(f.length / 2);
    return f.length % 2 ? f[m] : Math.round((f[m - 1] + f[m]) / 2);
  }
  function norm(it) {
    const t = Array.isArray(it.t) ? it.t.map(x => [String(x[0] || ''), Number(x[1]) || 0]) : [];
    const id = String(it.id == null ? '' : it.id), slug = String(it.slug || '');
    const href = String(it.href || (slug && id ? '/region/' + slug + '.html#' + encodeURIComponent(id) : ''));
    return {
      id: id, name: String(it.name || ''), cat: String(it.cat || ''), type: String(it.type || ''), k: favType(it.k || 'academy'),
      course: String(it.course || ''), dong: String(it.dong || ''), addr: String(it.addr || ''), phone: String(it.phone || ''),
      cap: Number(it.cap) || 0, tmin: Number(it.tmin) || 0, tmax: Number(it.tmax) || 0, t: t,
      tsrc: String(it.tsrc || ''), status: String(it.status || ''), realm: String(it.realm || ''),
      med: Number(it.med) || medianOf(t), slug: slug, label: String(it.label || ''), meta: String(it.meta || ''), href: href
    };
  }
  function mapQ(it) { return encodeURIComponent((it.name + ' ' + (it.addr || it.label || '')).trim()); }
  function favHref(it) {
    if (it.href) return it.href;
    if (it.slug && it.id) return '/region/' + encodeURIComponent(it.slug) + '.html#' + encodeURIComponent(it.id);
    return '#';
  }
  function mapsHtml(it) {
    const q = mapQ(it);
    return '<a class="mbtn" target="_blank" rel="noopener" href="https://map.naver.com/p/search/' + q + '">네이버지도</a>' +
      '<a class="mbtn" target="_blank" rel="noopener" href="https://map.kakao.com/link/search/' + q + '">카카오맵</a>';
  }
  function telHtml(it) {
    return it.phone ? '<a class="tel" href="tel:' + esc(String(it.phone).replace(/[^\d+]/g, '')) + '">📞 ' + esc(it.phone) + '</a>' : '<span class="sub">전화 미등록</span>';
  }
  function priceRange(it) {
    if (!it.tmin) return '교습비 미공개';
    return it.tmin === it.tmax ? won(it.tmin) : won(it.tmin) + ' ~ ' + won(it.tmax);
  }

  /* ---------------- 상태 ---------------- */
  let FAV = null, CMP = null;
  function loadFav() {
    if (FAV) return FAV;
    let f = readJSON(FAV_KEY, null);
    if (!f || typeof f !== 'object' || Array.isArray(f)) {
      f = {};
      const legacy = readJSON(FAV_LEGACY_KEY, null);
      if (legacy && typeof legacy === 'object' && !Array.isArray(legacy)) {
        Object.keys(legacy).forEach(function (id) {
          const e = legacy[id]; if (!e || !e.it) return;
          const s = norm(Object.assign({}, e.it, { k: 'academy', id: e.it.id || id }));
          if (!s.id) return;
          f[favKey('academy', s.id)] = { it: s, note: String(e.note || ''), ts: Number(e.ts) || Date.now() };
        });
        FAV = f; writeJSON(FAV_KEY, FAV);
        return FAV;
      }
    }
    FAV = f;
    return FAV;
  }
  function loadCmp() { if (!CMP) CMP = readJSON(CMP_KEY, []); if (!Array.isArray(CMP)) CMP = []; return CMP; }
  function saveFav() { writeJSON(FAV_KEY, FAV); }
  function saveCmp() { writeJSON(CMP_KEY, CMP); }
  function dispatch(type) {
    for (const f of listeners.slice()) { try { f(type || 'change'); } catch (e) { } }
    try { window.dispatchEvent(new CustomEvent('astore', { detail: { type: type || 'change' } })); } catch (e) { }
    updateBadges(); syncFavButtons();
    if (favModal && !favModal.hidden) renderFavModal();
  }

  function isFav(id, type) { return !!loadFav()[favKey(type || 'academy', id)]; }
  function getNote(id, type) { const f = loadFav()[favKey(type || 'academy', id)]; return f ? (f.note || '') : ''; }
  function toggleFav(it, type) {
    const s = norm(it), k = favKey(type || s.k || 'academy', s.id), f = loadFav();
    if (f[k]) { delete f[k]; saveFav(); dispatch('fav'); toast('찜에서 뺐어요'); return false; }
    f[k] = { it: s, note: '', ts: Date.now() };
    saveFav(); dispatch('fav');
    toast(s.k === 'academy' ? '★ 찜한 학원에 담았어요' : '★ 찜에 담았어요 (' + FAV_TYPES[s.k].label + ')'); return true;
  }
  function setNote(id, note, type) {
    const f = loadFav(), k = favKey(type || 'academy', id);
    if (f[k]) { f[k].note = String(note || ''); saveFav(); dispatch('note'); return true; }
    return false;
  }
  function saveNoteAndFav(it, note, type) {
    const s = norm(it), f = loadFav(), k = favKey(type || s.k || 'academy', s.id);
    if (!f[k]) f[k] = { it: s, note: '', ts: Date.now() };
    f[k].note = String(note || '');
    saveFav(); dispatch('note'); return true;
  }
  function removeFav(keyOrId, type) {
    const f = loadFav(), k = String(keyOrId == null ? '' : keyOrId);
    let hit = f[k] ? k : (f[favKey(type || 'academy', k)] ? favKey(type || 'academy', k) : '');
    if (!hit && k.indexOf(':') < 0) { const alt = Object.keys(f).find(x => x.slice(x.indexOf(':') + 1) === k); if (alt) hit = alt; }
    if (hit) { delete f[hit]; saveFav(); dispatch('fav'); }
  }
  function favList() {
    const f = loadFav();
    return Object.keys(f).map(k => {
      const e = f[k] || {}; const it = norm(e.it || {});
      const t = k.indexOf(':') > 0 ? favType(k.slice(0, k.indexOf(':'))) : favType(it.k);
      return { key: k, id: it.id, type: t, it: it, note: e.note || '', ts: e.ts || 0 };
    }).sort((a, b) => b.ts - a.ts);
  }
  function syncFavButtons(root) {
    (root || document).querySelectorAll('[data-fav-toggle]').forEach(function (b) {
      const type = b.getAttribute('data-fav-type') || 'academy';
      const on = isFav(b.getAttribute('data-fav-toggle'), type);
      b.classList.toggle('on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.textContent = on ? (b.getAttribute('data-fav-on') || '★ 찜됨') : (b.getAttribute('data-fav-off') || '☆ 찜');
    });
  }

  function isCmp(id) { return loadCmp().some(x => String(x.id) === String(id)); }
  function toggleCmp(it) {
    const s = norm(it), arr = loadCmp();
    const i = arr.findIndex(x => String(x.id) === s.id);
    if (i >= 0) { arr.splice(i, 1); saveCmp(); dispatch('cmp'); renderTray(); toast('비교함에서 뺐어요'); return false; }
    if (arr.length >= MAX_CMP) { toast('최대 ' + MAX_CMP + '곳까지 나란히 비교할 수 있어요'); return false; }
    arr.push(s); saveCmp(); dispatch('cmp'); renderTray(); toast('⚖️ 비교함에 담았어요 (' + arr.length + '/' + MAX_CMP + ')'); return true;
  }
  function removeCmp(id) {
    const arr = loadCmp(); const i = arr.findIndex(x => String(x.id) === String(id));
    if (i >= 0) { arr.splice(i, 1); saveCmp(); dispatch('cmp'); renderTray(); }
  }
  function clearCmp() { CMP = []; saveCmp(); dispatch('cmp'); renderTray(); }

  /* ---------------- 토스트 ---------------- */
  let toastEl = null, toastTimer = null;
  function toast(msg) {
    if (!toastEl) { toastEl = document.createElement('div'); toastEl.id = 'aaToast'; toastEl.className = 'toast'; toastEl.setAttribute('role', 'status'); toastEl.setAttribute('aria-live', 'polite'); document.body.appendChild(toastEl); }
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('show'), 1900);
  }
  function copy(text, okMsg) {
    const done = () => toast(okMsg || '복사했어요');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, () => fallbackCopy(text, done));
    } else fallbackCopy(text, done);
  }
  function fallbackCopy(text, done) {
    try {
      const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta); done();
    } catch (e) { toast('복사하지 못했어요. 주소창 링크를 복사해 주세요'); }
  }

  /* ---------------- 하단 비교 바 ---------------- */
  let trayEl = null, trayN = null, trayChips = null, trayGo = null;
  function ensureTray() {
    if (trayEl) return;
    trayEl = document.createElement('div');
    trayEl.className = 'ctray'; trayEl.id = 'cmpTray'; trayEl.hidden = true;
    trayEl.innerHTML = '<div class="ctray-in"><div class="ctray-info"><b>⚖️ 비교함 <span id="ctrayN">0</span>곳</b>' +
      '<div class="ctray-chips" id="ctrayChips"></div></div>' +
      '<div class="ctray-acts"><button class="btn ghost" id="ctrayClear" type="button">비우기</button>' +
      '<button class="btn teal" id="ctrayGo" type="button">나란히 비교하기</button></div></div>';
    document.body.appendChild(trayEl);
    trayN = trayEl.querySelector('#ctrayN'); trayChips = trayEl.querySelector('#ctrayChips'); trayGo = trayEl.querySelector('#ctrayGo');
    trayEl.addEventListener('click', e => {
      const rm = e.target.closest('[data-rm]');
      if (rm) { removeCmp(rm.getAttribute('data-rm')); return; }
      if (e.target.closest('#ctrayClear')) { clearCmp(); toast('비교함을 비웠어요'); return; }
      if (e.target.closest('#ctrayGo')) openCompareModal();
    });
  }
  function renderTray() {
    ensureTray();
    const arr = loadCmp();
    trayEl.hidden = arr.length === 0;
    document.body.classList.toggle('has-tray', arr.length > 0);
    trayN.textContent = arr.length;
    trayChips.innerHTML = arr.map(x => '<span class="tchip">' + esc(x.name) + '<button type="button" data-rm="' + esc(x.id) + '" aria-label="비교에서 빼기">×</button></span>').join('');
    trayGo.disabled = arr.length < 2;
    trayGo.textContent = arr.length < 2 ? '2곳 이상 선택' : '나란히 비교하기 (' + arr.length + '곳)';
    updateBadges();
  }
  function updateBadges() {
    const favN = favList().length, cmpN = loadCmp().length;
    document.querySelectorAll('[data-fav-count]').forEach(el => { el.textContent = favN; el.hidden = favN === 0; });
    document.querySelectorAll('[data-cmp-count]').forEach(el => { el.textContent = cmpN; el.hidden = cmpN === 0; });
  }

  /* ---------------- 모달 공통 ---------------- */
  let cmpModal = null, favModal = null, favFilter = 'ALL';
  function ensureModals() {
    if (!cmpModal) {
      cmpModal = document.createElement('div');
      cmpModal.className = 'cmodal'; cmpModal.id = 'cmpModal'; cmpModal.hidden = true;
      cmpModal.innerHTML = '<div class="cmodal-bg" data-close></div><div class="cmodal-panel" role="dialog" aria-modal="true" aria-label="학원 나란히 비교">' +
        '<div class="cmodal-head"><h3>⚖️ 학원 나란히 비교</h3><button type="button" class="cmodal-x" data-close aria-label="닫기">✕</button></div>' +
        '<div class="cmodal-body" id="cmpModalBody"></div></div>';
      document.body.appendChild(cmpModal);
      cmpModal.addEventListener('click', e => {
        if (e.target.closest('[data-close]')) { closeModals(); return; }
        const rm = e.target.closest('[data-cmp-remove]');
        if (rm) { removeCmp(rm.getAttribute('data-cmp-remove')); if (loadCmp().length >= 2) renderCompareModal(); else closeModals(); return; }
        if (e.target.closest('[data-cmp-clear]')) { clearCmp(); closeModals(); toast('비교함을 비웠어요'); return; }
        const od = e.target.closest('[data-open-detail]');
        if (od && window.AOpenDetailById) {
          const ok = window.AOpenDetailById(od.getAttribute('data-open-detail'));
          if (ok !== false) { e.preventDefault(); closeModals(); }
        }
      });
    }
    if (!favModal) {
      favModal = document.createElement('div');
      favModal.className = 'cmodal'; favModal.id = 'favModal'; favModal.hidden = true;
      favModal.innerHTML = '<div class="cmodal-bg" data-close></div><div class="cmodal-panel" role="dialog" aria-modal="true" aria-label="찜한 곳 모아보기 (학원·돌봄·학교·유치원·도서관·체육)">' +
        '<div class="cmodal-head"><h3>★ 찜한 곳 <span class="cmodal-n" id="favModalN"></span></h3><button type="button" class="cmodal-x" data-close aria-label="닫기">✕</button></div>' +
        '<div class="cmodal-body" id="favModalBody"></div></div>';
      document.body.appendChild(favModal);
      favModal.addEventListener('click', e => {
        if (e.target.closest('[data-close]')) { closeModals(); return; }
        const fl = e.target.closest('[data-fav-filter]');
        if (fl) { favFilter = fl.getAttribute('data-fav-filter') || 'ALL'; renderFavModal(); return; }
        const rm = e.target.closest('[data-fav-remove]');
        if (rm) { removeFav(rm.getAttribute('data-fav-remove')); renderFavModal(); return; }
        const cp = e.target.closest('[data-fav-cmp]');
        if (cp) {
          const f = loadFav()[cp.getAttribute('data-fav-cmp')];
          if (f) { toggleCmp(f.it); renderFavModal(); }
          return;
        }
        const od = e.target.closest('[data-open-detail]');
        if (od) {
          const key = od.getAttribute('data-open-detail') || '';
          const ci = key.indexOf(':');
          const t = ci > 0 ? key.slice(0, ci) : 'academy';
          const id = ci > 0 ? key.slice(ci + 1) : key;
          if (window.AOpenDetailById && t === pageType()) {
            const ok = window.AOpenDetailById(id);
            if (ok !== false) { e.preventDefault(); closeModals(); }
          }
        }
      });
      favModal.addEventListener('input', e => {
        const ta = e.target.closest('.fav-note');
        if (!ta) return;
        const id = ta.getAttribute('data-note');
        const f = loadFav()[id];
        if (f) { f.note = ta.value; saveFav(); }
      });
    }
  }
  function closeModals() {
    if (cmpModal) cmpModal.hidden = true;
    if (favModal) favModal.hidden = true;
    document.body.classList.remove('modal-open');
  }
  function anyModalOpen() { return (cmpModal && !cmpModal.hidden) || (favModal && !favModal.hidden); }

  /* ---------------- 나란히 비교 모달 ---------------- */
  function renderCompareModal() {
    ensureModals();
    const arr = loadCmp();
    const body = cmpModal.querySelector('#cmpModalBody');
    if (arr.length < 2) { body.innerHTML = '<div class="empty"><span class="empty-ic">⚖️</span><b>비교할 학원이 부족해요</b><small>목록에서 ⚖️ 비교 버튼을 눌러 2곳 이상 담아 주세요.</small></div>'; return; }
    const meds = arr.map(x => x.med || medianOf(x.t)).filter(v => v > 0);
    const minMed = meds.length >= 2 ? Math.min.apply(null, meds) : -1;
    const cols = arr.map(it => {
      const med = it.med || medianOf(it.t);
      const best = minMed > 0 && med === minMed;
      const tlen = (it.t || []).length;
      const href = '/region/' + esc(it.slug) + '.html#' + encodeURIComponent(it.id);
      return '<div class="cmpcol' + (best ? ' best' : '') + '">' +
        (best ? '<span class="best-badge">교습비 중위 최저</span>' : '') +
        '<div class="cmp-col-h"><a class="h" href="' + href + '" data-open-detail="' + esc(it.id) + '">' + esc(it.name) + '</a>' +
        '<div class="cmp-hosp-sub"><span class="badge ' + catClass(it.cat) + '">' + esc(it.cat) + '</span><span class="badge ghost">' + esc(it.type) + '</span>' +
        (it.label ? '<span class="tag">' + esc(it.label) + '</span>' : '') + '</div></div>' +
        '<div class="cmp-price"><b class="num">' + (med ? won(med) : '-') + '</b><span class="sub"> 과정별 교습비 중위</span></div>' +
        '<dl class="cmp-dl">' +
        '<div><dt>분류</dt><dd>' + esc(it.cat) + (it.realm ? ' · ' + esc(it.realm) : '') + '</dd></div>' +
        '<div><dt>과정 수</dt><dd>' + (tlen ? tlen + '개 과정' : '과정 정보 없음') + '</dd></div>' +
        '<div><dt>교습비 최저 ~ 최고</dt><dd>' + (it.tmin ? won(it.tmin) + ' ~ ' + won(it.tmax) : '미공개') + '</dd></div>' +
        '<div><dt>교습비 출처</dt><dd>' + esc(it.tsrc || '미공개') + (it.status ? '<span class="sub">운영 상태 · ' + esc(it.status) + '</span>' : '') + '</dd></div>' +
        '<div><dt>정원</dt><dd>' + (it.cap ? it.cap.toLocaleString('ko-KR') + '명' : '-') + '</dd></div>' +
        '<div><dt>동네</dt><dd>' + esc(it.dong || '-') + '</dd></div>' +
        '<div><dt>주소</dt><dd>' + esc(it.addr || '-') + '</dd></div>' +
        '<div><dt>전화</dt><dd>' + telHtml(it) + '</dd></div>' +
        '<div><dt>길찾기</dt><dd class="maplinks">' + mapsHtml(it) + '</dd></div>' +
        '<div><dt>상세</dt><dd><a class="vlink" href="' + href + '" data-open-detail="' + esc(it.id) + '">과정별 교습비 보기 →</a> ' +
        '<button type="button" class="mini-x" data-cmp-remove="' + esc(it.id) + '">비교에서 빼기</button></dd></div>' +
        '</dl></div>';
    }).join('');
    body.innerHTML = '<p class="cmodal-sub">' + esc(arr.length) + '곳 나란히 비교 · 교습비는 교육청 등록 기준(과정별 최저~최고) · 실제 수강료와 기타경비는 학원에 확인하세요.</p>' +
      '<div class="cmpgrid" style="--n:' + arr.length + '">' + cols + '</div>' +
      '<div class="cmp-foot"><button type="button" class="btn ghost" data-cmp-clear>비교함 비우기</button></div>';
  }
  function openCompareModal() {
    const arr = loadCmp();
    if (arr.length < 2) { toast('⚖️ 비교할 학원을 2곳 이상 담아 주세요'); return; }
    ensureModals(); renderCompareModal();
    cmpModal.hidden = false; document.body.classList.add('modal-open');
    const x = cmpModal.querySelector('.cmodal-x'); if (x) try { x.focus(); } catch (e) { }
  }

  /* ---------------- 찜한 곳 모아보기 모달 (5탭 통합) ---------------- */
  function favItemHtml(f) {
    const it = f.it, type = favType(f.type), meta = FAV_TYPES[type], key = f.key, isAc = type === 'academy';
    const href = favHref(it);
    const cmpOn = isAc && isCmp(it.id);
    const line = isAc
      ? [it.course, it.dong, it.cap ? '정원 ' + it.cap + '명' : '', priceRange(it)].filter(Boolean).map(esc).join(' · ')
      : [it.meta, it.addr].filter(Boolean).map(esc).join(' · ');
    const badges = '<span class="ftype ft-' + type + '"><span aria-hidden="true">' + meta.icon + '</span>' + meta.label + '</span>' +
      (isAc
        ? '<span class="badge ' + catClass(it.cat) + '">' + esc(it.cat) + '</span><span class="badge ghost">' + esc(it.type) + '</span>'
        : (it.cat ? '<span class="badge ghost">' + esc(it.cat) + '</span>' : '') + (it.type && it.type !== it.cat ? '<span class="badge ghost">' + esc(it.type) + '</span>' : '')) +
      (it.label ? '<span class="tag">' + esc(it.label) + '</span>' : '');
    return '<div class="favitem" data-fid="' + esc(key) + '" data-ftype="' + type + '">' +
      '<div class="fav-top"><div class="fav-badges">' + badges + '</div>' +
      '<button type="button" class="fav-del" data-fav-remove="' + esc(key) + '">✕ 빼기</button></div>' +
      '<a class="fav-name" href="' + esc(href) + '" data-open-detail="' + esc(key) + '">' + esc(it.name) + '</a>' +
      '<div class="fav-meta">' + line + '</div>' +
      (isAc ? '<textarea class="fav-note" data-note="' + esc(key) + '" rows="2" aria-label="' + esc(it.name) + ' 상담 메모" placeholder="상담 메모 (예: 레벨테스트 12/27 4시 · 셔틀 노선 확인)">' + esc(f.note) + '</textarea>' : '') +
      '<div class="fav-acts">' + telHtml(it) + mapsHtml(it) +
      '<a class="mbtn" href="' + esc(href) + '" data-open-detail="' + esc(key) + '">상세 보기</a>' +
      (isAc ? '<button type="button" class="mbtn' + (cmpOn ? ' on' : '') + '" data-fav-cmp="' + esc(key) + '">' + (cmpOn ? '✓ 비교 중' : '⚖️ 비교 담기') + '</button>' : '') + '</div>' +
      '</div>';
  }
  function renderFavModal() {
    ensureModals();
    const list = favList();
    favModal.querySelector('#favModalN').textContent = list.length ? list.length + '곳' : '';
    const body = favModal.querySelector('#favModalBody');
    if (!list.length) {
      body.innerHTML = '<div class="empty"><span class="empty-ic">★</span><b>아직 찜한 곳이 없어요</b><small>목록이나 상세 화면에서 ★ 찜을 누르면 여기에 모여요.<br>학원·돌봄·학교·유치원·도서관·체육시설을 한곳에서 모아 볼 수 있어요.</small></div>';
      return;
    }
    const counts = {}; FAV_TYPE_ORDER.forEach(t => { counts[t] = 0; });
    list.forEach(f => { const t = favType(f.type); counts[t] = (counts[t] || 0) + 1; });
    const present = FAV_TYPE_ORDER.filter(t => counts[t] > 0);
    if (favFilter !== 'ALL' && !counts[favFilter]) favFilter = 'ALL';
    const chips = '<div class="fav-chips" role="tablist" aria-label="찜 구분">' +
      '<button type="button" class="fav-chip' + (favFilter === 'ALL' ? ' on' : '') + '" data-fav-filter="ALL" role="tab" aria-selected="' + (favFilter === 'ALL' ? 'true' : 'false') + '">전체 <small>' + list.length + '</small></button>' +
      present.map(t => '<button type="button" class="fav-chip' + (favFilter === t ? ' on' : '') + '" data-fav-filter="' + t + '" role="tab" aria-selected="' + (favFilter === t ? 'true' : 'false') + '"><span aria-hidden="true">' + FAV_TYPES[t].icon + '</span>' + FAV_TYPES[t].label + ' <small>' + counts[t] + '</small></button>').join('') +
      '</div>';
    const shown = favFilter === 'ALL' ? list : list.filter(f => favType(f.type) === favFilter);
    const cards = shown.map(favItemHtml).join('');
    body.innerHTML = '<p class="cmodal-sub">찜한 곳은 이 브라우저에만 저장됩니다. 학원은 상담 메모와 ⚖️ 나란히 비교(최대 4곳)를 함께 쓸 수 있어요.</p>' + chips + '<div class="favlist">' + cards + '</div>';
  }
  function openFavModal() {
    ensureModals(); favFilter = 'ALL'; renderFavModal();
    favModal.hidden = false; document.body.classList.add('modal-open');
    const x = favModal.querySelector('.cmodal-x'); if (x) try { x.focus(); } catch (e) { }
  }

  function refreshUI() { renderTray(); updateBadges(); syncFavButtons(); if (favModal && !favModal.hidden) renderFavModal(); if (cmpModal && !cmpModal.hidden) renderCompareModal(); }

  function init() {
    ensureModals(); ensureTray(); renderTray();
    document.addEventListener('click', e => {
      if (e.target.closest('[data-open-favs]')) { e.preventDefault(); openFavModal(); return; }
      if (e.target.closest('[data-open-compare]')) { e.preventDefault(); openCompareModal(); return; }
      const sf = e.target.closest('[data-mnav-search]');
      if (sf) {
        e.preventDefault();
        const inp = document.getElementById('q') || document.getElementById('gs');
        if (inp) { try { inp.scrollIntoView({ block: 'center' }); inp.focus(); } catch (x) { inp.focus(); } }
        return;
      }
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && anyModalOpen()) closeModals(); });
    window.addEventListener('storage', e => {
      if (e.key === FAV_KEY || e.key === FAV_LEGACY_KEY) { FAV = null; refreshUI(); }
      if (e.key === CMP_KEY) { CMP = null; renderCmpAfterStorage(); }
    });
  }
  function renderCmpAfterStorage() { renderTray(); if (cmpModal && !cmpModal.hidden) renderCompareModal(); updateBadges(); }

  window.AStore = {
    norm: norm, isFav: isFav, toggleFav: toggleFav, getNote: getNote, setNote: setNote, saveNoteAndFav: saveNoteAndFav,
    removeFav: removeFav, favList: favList, syncFavButtons: syncFavButtons, favKey: favKey, pageType: pageType, FAV_TYPES: FAV_TYPES,
    isCmp: isCmp, toggleCmp: toggleCmp, removeCmp: removeCmp, clearCmp: clearCmp, cmpList: () => loadCmp().slice(), MAX_CMP: MAX_CMP,
    openFavModal: openFavModal, openCompareModal: openCompareModal, closeModals: closeModals,
    toast: toast, copy: copy, mapsHtml: mapsHtml, telHtml: telHtml, priceRange: priceRange, medianOf: medianOf, catClass: catClass,
    on: fn => { listeners.push(fn); return () => { const i = listeners.indexOf(fn); if (i >= 0) listeners.splice(i, 1); }; },
    refresh: refreshUI
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();

/* 모눈 공책 테마 — 모바일 sticky 연령대 칩이 붙을 위치(헤더 높이)를 CSS 변수(--hdrtop)로 동기화 */
(function () {
  function syncHeaderTop() {
    var h = document.querySelector('header.top');
    if (!h) return;
    var px = Math.max(0, Math.round(h.getBoundingClientRect().height));
    document.documentElement.style.setProperty('--hdrtop', px + 'px');
  }
  window.addEventListener('resize', syncHeaderTop);
  window.addEventListener('ageo', function () { setTimeout(syncHeaderTop, 80); });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', syncHeaderTop); else syncHeaderTop();
  setTimeout(syncHeaderTop, 400);
  setTimeout(syncHeaderTop, 1200);
})();

/* 2026-12-31 SEO — 지역 페이지 #empty 문구.
   정적 HTML(#empty)에는 결과가 0곳일 때만 문구를 넣고, 결과가 있을 때는 비워 둔 뒤
   JS 필터·검색으로 0곳이 되면 여기서 문구를 채운다(문구가 페이지 HTML에 상시 박히지 않게 외부 JS에 둠). */
window.AcademyEmptyMsg = window.AcademyEmptyMsg || {
  region: "<strong>조건에 맞는 학원이 없습니다.</strong>검색어나 필터를 바꿔 보세요.",
  schools: "<strong>조건에 맞는 학교가 없습니다.</strong>검색어나 필터를 바꿔 보세요.",
  kids: "<strong>조건에 맞는 유치원이 없습니다.</strong>검색어나 필터를 바꿔 보세요.",
  library: "<strong>조건에 맞는 도서관이 없습니다.</strong>검색어나 필터를 바꿔 보세요.",
  sports: "<strong>조건에 맞는 시설이 없습니다.</strong>검색어나 필터를 바꿔 보세요.",
  dolbom: "<strong>조건에 맞는 돌봄·아동센터가 없습니다.</strong>검색어나 유형 필터를 바꿔 보세요.",
  safety: "<strong>조건에 맞는 어린이보호구역·어린이놀이시설이 없습니다.</strong>검색어나 시설종류·설치장소 필터를 바꿔 보세요."
};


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
