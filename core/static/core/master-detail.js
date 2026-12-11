/* Wide screens only: choosing a row in a list swaps the detail pane beside it, without a page load.
 * Every page works without this file: each row is a plain link to ?item=<id>, which the server
 * answers with the whole page. Below 64rem the pane is hidden and this script does nothing. */
(function () {
  var wide = window.matchMedia('(min-width: 64rem)');
  var root = document.querySelector('[data-master-detail]');
  if (!root || !window.fetch || !window.URL) { return; }

  var pane = root.querySelector('.split-pane');
  if (!pane) { return; }
  var token = 0;

  function rowLink(target) {
    var link = target.closest ? target.closest('a.row-link') : null;
    return link && root.contains(link) ? link : null;
  }

  function mark(id) {
    root.querySelectorAll('[data-item]').forEach(function (row) {
      if (!row.matches('.card')) { return; }
      var link = row.querySelector('a.row-link');
      var on = row.getAttribute('data-item') === String(id);
      row.classList.toggle('is-selected', on);
      if (link) {
        if (on) { link.setAttribute('aria-current', 'true'); } else { link.removeAttribute('aria-current'); }
      }
    });
  }

  function fragmentUrl(href) {
    var url = new URL(href, location.href);
    url.searchParams.set('fragment', '1');
    return url.toString();
  }

  function show(html, id, focus) {
    var holder = document.createElement('div');
    holder.innerHTML = html;
    var fresh = holder.firstElementChild;
    if (!fresh) { return false; }
    pane.replaceChildren(fresh);
    mark(id);
    if (focus) { fresh.focus({ preventScroll: true }); }
    return true;
  }

  function load(href, id, push, focus) {
    var mine = ++token;
    return fetch(fragmentUrl(href), { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      .then(function (response) {
        var type = response.headers.get('content-type') || '';
        if (!response.ok || response.redirected || type.indexOf('text/html') !== 0) { throw new Error('no pane'); }
        return response.text();
      })
      .then(function (html) {
        if (mine !== token) { return; }  // a newer choice has already been made
        if (!show(html, id, focus)) { throw new Error('empty pane'); }
        if (push) { history.pushState({ khItem: id }, '', href); }
      })
      .catch(function () {
        if (mine !== token) { return; }
        // Not available (offline, signed out, deleted): do it the plain way.
        location.href = href;
      });
  }

  root.addEventListener('click', function (event) {
    if (!wide.matches || event.defaultPrevented || event.button !== 0) { return; }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) { return; }
    var link = rowLink(event.target);
    if (!link) { return; }
    var url = new URL(link.getAttribute('href'), location.href);
    var id = url.searchParams.get('item');
    if (!id) { return; }
    event.preventDefault();
    load(url.pathname + url.search, id, true, true);
  });

  window.addEventListener('popstate', function () {
    if (!wide.matches) { location.reload(); return; }
    var id = new URL(location.href).searchParams.get('item');
    var first = root.querySelector('.card[data-item]');
    id = id || (first ? first.getAttribute('data-item') : '');
    if (id) { load(location.pathname + location.search, id, false, false); }
  });
})();
