// Keep the pages one tap away ready for when there is no signal. The service worker saves every
// page fetched this way. Quiet: idle time only, a few pages at a time, never in data-saver mode.
(function () {
  var ID = '[0-9a-f-]{36}';
  var WANTED = new RegExp(
    '^/households/$|^/sync/$|^/h/' + ID + '/(' +
    '(stock|recipes|plan|groceries|tools|more)/|stock/history/|recipes/\\d+/|' +
    'stock/\\d+/(used|move|discard)/|stock/add/|stock/food/new/|stock/dish/new/|stock/\\d+/edit/|plan/add/|plan/\\d+/(cook|remove|edit)/|recipes/new/|recipes/\\d+/(edit|delete)/)$|^/h/' + ID + '/foods\\.json$'
  );
  window.khPrefetchWanted = WANTED; // read by tests/core/test_offline_routes.py

  if (!document.body.hasAttribute('data-prefetch') || !navigator.onLine) { return; }
  if (!/^\/h\/[0-9a-f-]{36}\//.test(location.pathname)) { return; }
  if (navigator.connection && navigator.connection.saveData) { return; }

  var MAX_PAGES = 120;
  var FRESH_MS = 15 * 60 * 1000;
  var PARALLEL = 2;
  var DEPTH = 2;

  var recent = {};
  try { recent = JSON.parse(localStorage.getItem('kh-prefetched') || '{}'); } catch (error) { recent = {}; }

  function wanted(root) {
    var found = [];
    root.querySelectorAll('.site-nav a[href], .tabs a[href], main a[href]').forEach(function (link) {
      var url = new URL(link.getAttribute('href'), location.href);
      // The plan's "add" page is one page per kind of item.
      var kind = /\/plan\/add\/$/.test(url.pathname) && /^\?kind=(cook|prep)$/.test(url.search) ? url.search : '';
      var path = url.pathname + kind;
      if (url.origin === location.origin && WANTED.test(url.pathname) && found.indexOf(path) < 0) {
        found.push(path);
      }
    });
    return found;
  }

  var queue = wanted(document).filter(function (path) { return path !== location.pathname; })
    .map(function (path) { return { path: path, depth: 1 }; });
  var seen = {};
  queue.forEach(function (item) { seen[item.path] = true; });
  seen[location.pathname] = true;
  var started = 0;

  function remember() {
    try { localStorage.setItem('kh-prefetched', JSON.stringify(recent)); } catch (error) { /* blocked */ }
  }

  function next() {
    var item = queue.shift();
    if (!item) { return Promise.resolve(); }
    var age = Date.now() - (recent[item.path] || 0);
    if (age < FRESH_MS || started >= MAX_PAGES) { return next(); }
    started += 1;
    return fetch(item.path, { headers: { 'X-KH-Prefetch': '1' }, credentials: 'same-origin' })
      .then(function (response) {
        if (!response.ok || response.redirected) { return null; }
        recent[item.path] = Date.now();
        return item.depth < DEPTH ? response.text() : null;
      })
      .then(function (html) {
        if (!html) { return; }
        var parsed = new DOMParser().parseFromString(html, 'text/html');
        wanted(parsed).forEach(function (path) {
          if (!seen[path]) { seen[path] = true; queue.push({ path: path, depth: item.depth + 1 }); }
        });
      })
      .catch(function () { /* offline again: stop quietly */ })
      .then(next);
  }

  // The saved food list (used foods, own foods, essentials): the service worker keeps it, so
  // adding stock can be done without signal. The server answers 304 when nothing changed.
  function saveFoods() {
    var id = location.pathname.split('/')[2];
    fetch('/h/' + id + '/foods.json', { credentials: 'same-origin' }).catch(function () { /* offline */ });
  }

  function run() {
    saveFoods();
    var workers = [];
    for (var i = 0; i < PARALLEL; i += 1) { workers.push(next()); }
    Promise.all(workers).then(remember);
  }

  if ('requestIdleCallback' in window) { requestIdleCallback(run, { timeout: 4000 }); }
  else { setTimeout(run, 1500); }
})();
