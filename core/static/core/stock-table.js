/* The stock table. Every part works without this file: the panel is a plain GET form and the
 * − and + buttons are plain POST forms. The script only avoids full page loads (filters and
 * steps swap the table in place, scroll stays) and turns the panel into a sheet on small screens. */
(function () {
  var root = document.querySelector('[data-stock-table]');
  if (!root) { return; }
  var panel = root.querySelector('#stock-panel');
  var form = root.querySelector('#stock-filters');
  var wide = window.matchMedia('(min-width: 64rem)');
  // data-manual-apply: the panel only applies on its "Show N items" button (a plain page load),
  // because the page holds a form with unsaved ticks that a live swap would wipe.
  var manual = root.hasAttribute('data-manual-apply');
  var canFetch = !manual && !!(window.fetch && window.DOMParser && window.URLSearchParams);
  var DENSITY_KEY = 'kh-stock-density';
  var timer = null;
  var seq = 0;

  // ---- Panel as a sheet below 64rem ---------------------------------------------------------
  if (panel && panel.showModal) {
    root.classList.add('has-sheet');
    var open = root.querySelector('[data-open-filters]');
    var close = root.querySelector('[data-close-filters]');
    if (open) { open.hidden = false; open.addEventListener('click', function () { panel.showModal(); }); }
    if (close) { close.hidden = false; close.addEventListener('click', function () { panel.close(); }); }
    panel.addEventListener('click', function (event) { if (event.target === panel) { panel.close(); } });
    wide.addEventListener('change', function () { if (wide.matches && panel.open) { panel.close(); } });
  }

  // ---- Remember the density -----------------------------------------------------------------
  try {
    var saved = localStorage.getItem(DENSITY_KEY);
    var asked = new URLSearchParams(location.search).get('density');
    if (!asked && saved === 'compact') {
      var compact = form && form.querySelector('input[name="density"][value="compact"]');
      if (compact) { compact.checked = true; apply(); }
    }
  } catch (e) { /* storage unavailable */ }

  function remember() {
    var chosen = form && form.querySelector('input[name="density"]:checked');
    try { if (chosen) { localStorage.setItem(DENSITY_KEY, chosen.value); } } catch (e) { /* ignore */ }
  }

  // ---- Swap the table in place --------------------------------------------------------------
  function queryOf() {
    var params = new URLSearchParams(new FormData(form));
    params.forEach(function (value, key) { if (value === '') { params.delete(key); } });
    var text = params.toString();
    return location.pathname + (text ? '?' + text : '');
  }

  function swap(html, address) {
    var doc = new DOMParser().parseFromString(html, 'text/html');
    var main = doc.querySelector('.stock-main');
    var current = root.querySelector('.stock-main');
    if (!main || !current) { return false; }
    var scroll = window.scrollY;
    var focused = document.activeElement && document.activeElement.id;
    current.innerHTML = main.innerHTML;
    var fresh = doc.querySelector('#stock-filters');
    if (fresh && form) {
      // Counts and checked boxes come from the server; keep what the user is typing.
      var typed = form.querySelector('#stock-q');
      var kept = typed ? typed.value : '';
      form.innerHTML = fresh.innerHTML;
      var q = form.querySelector('#stock-q');
      if (q) { q.value = kept; }
    }
    if (focused) { var back = document.getElementById(focused); if (back) { back.focus(); } }
    window.scrollTo(0, scroll);
    if (address) { history.replaceState(null, '', address); }
    return true;
  }

  function load(address) {
    var mine = ++seq;
    return fetch(address, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      .then(function (r) { if (!r.ok) { throw new Error('status'); } return r.text(); })
      .then(function (html) { if (mine === seq) { swap(html, address); } });
  }

  function apply() {
    if (!canFetch || !form) { return; }
    remember();
    load(queryOf()).catch(function () { form.submit(); });
  }

  if (form && canFetch) {
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      apply();
      if (panel && panel.open) { panel.close(); }  // the sheet's "Show N items"
    });
    root.addEventListener('change', function (event) {
      var target = event.target;
      if (!target || !target.form || target.form.id !== 'stock-filters') { return; }
      apply();
    });
    root.addEventListener('input', function (event) {
      if (!event.target || event.target.id !== 'stock-q') { return; }
      clearTimeout(timer);
      timer = setTimeout(apply, 300);
    });
  }

  // ---- − and + : send the form, then refresh the table -------------------------------------
  function uuid() {
    if (window.crypto && crypto.randomUUID) { return crypto.randomUUID(); }
    return String(Date.now()) + Math.random().toString(16).slice(2);
  }

  root.addEventListener('submit', function (event) {
    var step = event.target;
    if (!canFetch || !step.matches || !step.matches('form[data-step]')) { return; }
    if (!navigator.onLine) { return; }  // offline: the normal form post is saved by the service worker
    event.preventDefault();
    var id = step.querySelector('input[name="kh_request_id"]');
    if (id && !id.value) { id.value = uuid(); }
    var when = step.querySelector('input[name="kh_occurred_at"]');
    if (when) { when.value = String(Date.now()); }
    var buttons = step.querySelectorAll('button');
    buttons.forEach(function (b) { b.disabled = true; });
    fetch(step.action, { method: 'POST', body: new FormData(step), credentials: 'same-origin', redirect: 'follow' })
      .then(function (r) { if (!r.ok) { throw new Error('status'); } return load(form ? queryOf() : location.href); })
      .catch(function () { step.submit(); });
  }, true);
})();
