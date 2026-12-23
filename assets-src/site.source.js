(function () {
  'use strict';
  var root = document.documentElement;
  function preferredTheme() {
    try { return localStorage.getItem('nift-theme') || 'auto'; } catch (e) { return 'auto'; }
  }
  function applyTheme(mode) {
    var dark = mode === 'dark' || (mode === 'auto' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    root.dataset.theme = dark ? 'dark' : 'light';
  }
  applyTheme(preferredTheme());
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    if (t.closest && t.closest('.theme-toggle')) {
      var next = root.dataset.theme === 'dark' ? 'light' : 'dark';
      try { localStorage.setItem('nift-theme', next); } catch (e) {}
      applyTheme(next);
    }
  });
  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () {
      if (preferredTheme() === 'auto') applyTheme('auto');
    });
  }

  // Mobile navigation
  var navBtn = document.querySelector('.nav-toggle');
  if (navBtn) {
    navBtn.addEventListener('click', function () {
      var open = document.body.classList.toggle('nav-open');
      navBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  document.querySelectorAll('.sidebar a').forEach(function (a) {
    a.addEventListener('click', function () { document.body.classList.remove('nav-open'); });
  });

  // Active sidebar link
  var here = window.location.pathname.replace(/\/index\.html$/, '/');
  if (here.charAt(here.length - 1) !== '/') here += '/';
  document.querySelectorAll('.nav-link').forEach(function (a) {
    try {
      var p = new URL(a.href, window.location.href).pathname;
      if (p === here) {
        a.classList.add('active');
        a.setAttribute('aria-current', 'page');
      }
    } catch (e) {}
  });

  // Copy code buttons (including plain Markdown fenced blocks)
  document.querySelectorAll('.prose pre').forEach(function (pre) {
    if (pre.closest('.code-block')) return;
    var holder = pre.parentElement && pre.parentElement.classList.contains('highlight') ? pre.parentElement : pre;
    if (holder.classList.contains('copy-host')) return;
    holder.classList.add('copy-host');
    holder.style.position = 'relative';
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'copy-button';
    btn.setAttribute('aria-label', 'Copy code');
    btn.textContent = 'Copy';
    btn.addEventListener('click', function () {
      var text = pre.innerText;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { flash(btn); });
      } else {
        var ta = document.createElement('textarea');
        ta.value = text; document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); flash(btn); } finally { ta.remove(); }
      }
    });
    holder.appendChild(btn);
  });
  document.querySelectorAll('.code-block').forEach(function (figure) {
    var pre = figure.querySelector('pre');
    var btn = figure.querySelector('[data-copy]');
    if (!pre || !btn) return;
    btn.addEventListener('click', function () {
      var text = pre.innerText;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { flash(btn); });
      } else {
        var ta = document.createElement('textarea');
        ta.value = text; document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); flash(btn); } finally { ta.remove(); }
      }
    });
  });
  function flash(btn) {
    var original = btn.textContent;
    btn.textContent = btn.dataset.copied || 'Copied';
    setTimeout(function () { btn.textContent = original; }, 1400);
  }

  // Tabs
  document.querySelectorAll('[data-tabs]').forEach(function (tabs) {
    var buttons = tabs.querySelectorAll('.tab-button');
    var panels = tabs.querySelectorAll('.tab-panel');
    function select(idx) {
      buttons.forEach(function (b, i) {
        var on = i === idx;
        b.classList.toggle('active', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      panels.forEach(function (p, i) { p.classList.toggle('active', i === idx); });
      var hero = tabs.closest('.hero');
      var cta = hero && hero.querySelector('.hero-cta');
      if (cta && buttons[idx] && buttons[idx].dataset.href) cta.href = buttons[idx].dataset.href;
    }
    buttons.forEach(function (b, i) {
      b.addEventListener('click', function () { select(i); });
      b.addEventListener('keydown', function (ev) {
        if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
        ev.preventDefault();
        var next = (i + (ev.key === 'ArrowRight' ? 1 : -1) + buttons.length) % buttons.length;
        select(next);
        buttons[next].focus();
      });
    });
  });

  // Search
  var dialog = document.getElementById('search-dialog');
  if (!dialog) return;
  var input = document.getElementById('search-input');
  var results = document.getElementById('search-results');
  var openBtn = document.querySelector('.search-open');
  var closeBtn = dialog.querySelector('.search-close');
  var indexCache = {};
  var activeIndex = -1;

  function openSearch() {
    dialog.hidden = false;
    document.body.style.overflow = 'hidden';
    loadIndex().then(function () { input.focus(); });
  }
  function closeSearch() {
    dialog.hidden = true;
    document.body.style.overflow = '';
  }
  function loadIndex() {
    var locale = dialog.dataset.locale || 'en';
    if (indexCache[locale]) return Promise.resolve(indexCache[locale]);
    var url = dialog.dataset.base + '/search/' + locale + '.json';
    return fetch(url).then(function (r) { if (!r.ok) throw new Error('search index ' + r.status); return r.json(); })
      .then(function (data) { data.records = data.records.map(function (r) { return Array.isArray(r) ? { t: r[0], u: r[1], h: r[2], x: r[3] } : r; }); indexCache[locale] = data; return data; });
  }
  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; });
  }
  function renderSearch(query) {
    var locale = dialog.dataset.locale || 'en';
    var data = indexCache[locale];
    if (!data) return;
    var q = query.trim().toLowerCase();
    var terms = q.split(/\s+/).filter(Boolean);
    var hits = [];
    if (!terms.length) {
      hits = data.records.slice(0, 8).map(function (r) { return { rec: r, score: 0, snippet: r.x ? r.x.slice(0, 140) : '' }; });
    } else {
      data.records.forEach(function (r) {
        var title = (r.t || '').toLowerCase();
        var head = (r.h || []).map(function (h) { return String(h[1]).toLowerCase(); }).join(' ');
        var text = (r.x || '').toLowerCase();
        var score = 0, ok = true;
        terms.forEach(function (term) {
          var ts = title.indexOf(term) >= 0 ? 40 : 0;
          var hs = head.indexOf(term) >= 0 ? 15 : 0;
          var xs = text.indexOf(term) >= 0 ? 4 : 0;
          if (ts + hs + xs === 0) ok = false;
          score += ts + hs + xs;
        });
        if (!ok) return;
        var pos = text.indexOf(terms[0]);
        var snippet = pos >= 0 ? r.x.slice(Math.max(0, pos - 50), pos + 160) : (r.x || '').slice(0, 140);
        hits.push({ rec: r, score: score, snippet: snippet });
      });
      hits.sort(function (a, b) { return b.score - a.score; });
      hits = hits.slice(0, 20);
    }
    activeIndex = hits.length ? 0 : -1;
    if (!hits.length) {
      results.innerHTML = '<p class="search-empty">' + escapeHtml(dialog.dataset.empty || 'No results') + '</p>';
      return;
    }
    results.innerHTML = hits.map(function (h, i) {
      return '<a class="search-result' + (i === 0 ? ' active' : '') + '" href="' + escapeHtml(h.rec.u) + '" role="option">'
        + '<strong>' + escapeHtml(h.rec.t || h.rec.u) + '</strong>'
        + '<small>' + escapeHtml(h.rec.u) + '</small>'
        + (h.snippet ? '<small>' + escapeHtml(h.snippet) + '</small>' : '') + '</a>';
    }).join('');
  }
  if (openBtn) openBtn.addEventListener('click', openSearch);
  if (closeBtn) closeBtn.addEventListener('click', closeSearch);
  dialog.addEventListener('click', function (ev) { if (ev.target === dialog) closeSearch(); });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === '/' && !/input|textarea|select/i.test((ev.target.tagName || ''))) {
      ev.preventDefault(); openSearch(); return;
    }
    if (ev.key === 'Escape' && !dialog.hidden) { closeSearch(); return; }
    if (dialog.hidden) return;
    var items = results.querySelectorAll('.search-result');
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      if (!items.length) return;
      ev.preventDefault();
      activeIndex = (activeIndex + (ev.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
      items.forEach(function (x, i) { x.classList.toggle('active', i === activeIndex); });
      items[activeIndex].scrollIntoView({ block: 'nearest' });
    }
    if (ev.key === 'Enter' && items[activeIndex]) { window.location.href = items[activeIndex].href; }
  });
  var timer = null;
  input.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(function () { renderSearch(input.value); }, 70);
  });
  loadIndex().then(function () { renderSearch(input.value); }).catch(function () {});

function makeScrollableFocusable() {
  document.querySelectorAll('.prose pre').forEach(function (pre) {
    if (!pre.hasAttribute('tabindex')) pre.setAttribute('tabindex', '0');
  });
}
makeScrollableFocusable();

})();
