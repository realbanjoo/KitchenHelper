// Quick actions made without signal. The service worker keeps them on the phone (kh-idb.js);
// this file shows them as "waiting", sends them when the connection is back, and never lets a
// change be applied twice (every form carries an id the server remembers). Pages work without it.
(function () {
  if (typeof khQueue === 'undefined') { return; }  // the saved list is unavailable: pages still work
  var text = document.currentScript ? document.currentScript.dataset : {};
  var user = document.body.getAttribute('data-user') || '';
  var onSyncPage = location.pathname === '/sync/';
  var sending = false;
  window.khPending = 0;

  function uuid() {
    if (window.crypto && crypto.randomUUID) { return crypto.randomUUID(); }
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      var r = Math.floor(Math.random() * 16);
      return (c === 'x' ? r : (r % 4) + 8).toString(16);
    });
  }

  // Buttons that need the server (they open a page that is not saved) rest while offline.
  function restOnlineOnly() {
    document.querySelectorAll('[data-online-only]').forEach(function (button) {
      button.disabled = !navigator.onLine;
    });
  }
  restOnlineOnly();
  window.addEventListener('online', restOnlineOnly);
  window.addEventListener('offline', restOnlineOnly);

  // Every quick action carries an id, so a change sent twice is applied once.
  document.querySelectorAll('form[data-offline-queue]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var field = form.querySelector('input[name="kh_request_id"]');
      if (field && !field.value) { field.value = uuid(); }
      // When it was done: a change sent later is dated from this, not from when it is sent.
      var when = form.querySelector('input[name="kh_occurred_at"]');
      if (when) { when.value = String(Date.now()); }
      // A form can name what it made in its waiting label: "New recipe: Pancakes".
      var from = form.getAttribute('data-label-from');
      var named = from && form.querySelector('[name="' + from + '"]');
      var label = form.querySelector('input[name="kh_label"]');
      if (named && named.value.trim() && label && label.value.indexOf(':') < 0) {
        label.value = label.value + ': ' + named.value.trim();
      }
    });
  });

  function mine(entries) {
    return entries.filter(function (entry) { return String(entry.userId) === user; });
  }

  function pathOf(address) { return new URL(address, location.href).pathname; }

  // ---- Showing what is waiting --------------------------------------------------------------
  function markWaiting(entries) {
    var waiting = {};
    mine(entries).forEach(function (entry) {
      // A change that creates something does not lock its page: you can add another one.
      var creates = new URLSearchParams(entry.body || '').get('kh_create') === '1';
      if (entry.status === 'pending' && !creates) { waiting[entry.url] = true; }
    });
    document.querySelectorAll('form[data-offline-queue], main a[href]:not(.tab)').forEach(function (node) {
      var path = pathOf(node.tagName === 'FORM' ? node.action : node.getAttribute('href'));
      if (!waiting[path] || node.hasAttribute('data-waiting')) { return; }
      node.setAttribute('data-waiting', '');
      node.classList.add('is-waiting');
      var badge = document.createElement('span');
      badge.className = 'waiting-badge';
      badge.textContent = text.waiting || 'Waiting';
      if (node.tagName === 'FORM') {
        node.querySelectorAll('button').forEach(function (button) { button.disabled = true; });
        node.appendChild(badge);
      } else {
        node.setAttribute('aria-disabled', 'true');
        node.addEventListener('click', function (event) { event.preventDefault(); });
        node.appendChild(badge);
      }
    });
  }

  function showCount(entries) {
    var waiting = mine(entries).filter(function (entry) { return entry.status === 'pending'; }).length;
    window.khPending = waiting;
    var box = document.querySelector('[data-offline-pending]');
    if (!box) { return; }
    var link = box.querySelector('a');
    var failed = mine(entries).filter(function (entry) { return entry.status === 'failed'; }).length;
    box.hidden = (waiting + failed === 0) || onSyncPage;
    var template = waiting === 1 ? text.one : text.many;
    link.textContent = (template || '').replace('@n@', String(waiting + failed));
  }

  function refresh() {
    return khQueue.all().then(function (entries) {
      showCount(entries);
      markWaiting(entries);
      if (onSyncPage) { drawSyncPage(entries); }
      return entries;
    }).catch(function () { return []; });
  }

  // ---- The sync page ------------------------------------------------------------------------
  function drawSyncPage(entries) {
    var list = document.querySelector('[data-sync-list]');
    if (!list) { return; }
    var data = list.dataset;
    list.textContent = '';
    if (!entries.length) {
      var empty = document.createElement('p');
      empty.className = 'muted';
      empty.textContent = data.empty;
      list.appendChild(empty);
    }
    entries.forEach(function (entry) {
      var box = document.createElement('div');
      box.className = 'sync-entry' + (entry.status === 'failed' ? ' failed' : '');
      var title = document.createElement('strong');
      var own = String(entry.userId) === user;
      title.textContent = own ? (entry.label || entry.url).replace(/\?$/, '') : data.someoneElse;
      var detail = document.createElement('p');
      detail.className = 'muted';
      detail.textContent = !own ? '' : entry.status === 'failed' ? entry.message : data.waiting;
      box.appendChild(title);
      box.appendChild(detail);
      if (entry.status === 'failed' || String(entry.userId) !== user) {
        var dismiss = document.createElement('button');
        dismiss.type = 'button';
        dismiss.className = 'quiet';
        dismiss.textContent = data.dismiss;
        dismiss.addEventListener('click', function () { khQueue.remove(entry.id).then(refresh); });
        box.appendChild(dismiss);
      }
      list.appendChild(box);
    });
    var offline = document.querySelector('[data-sync-offline]');
    if (offline) { offline.hidden = navigator.onLine; }
  }

  // ---- Sending ------------------------------------------------------------------------------
  function cookie(name) {
    var found = document.cookie.split('; ').filter(function (part) { return part.indexOf(name + '=') === 0; })[0];
    return found ? decodeURIComponent(found.slice(name.length + 1)) : '';
  }

  // What happened to one sent change: {sent: true}, {failed: 'why'} or {stop: true} (no signal).
  function judge(response) {
    if (response.headers.get('X-KH-Duplicate')) { return Promise.resolve({ sent: true }); }
    var landed = pathOf(response.url);
    if (landed.indexOf('/accounts/login') === 0 || landed.indexOf('/accounts/password/change') === 0) {
      return Promise.resolve({ stop: true });  // sign in or choose a password, then it is sent
    }
    if (response.status >= 500 || response.status === 408 || response.status === 429) {
      return Promise.resolve({ stop: true });  // the server is busy or restarting: try again later
    }
    if (response.status === 404) { return Promise.resolve({ failed: text.gone }); }
    if (!response.ok) { return Promise.resolve({ failed: text.failed }); }
    return response.text().then(function (html) {
      var page = new DOMParser().parseFromString(html, 'text/html');
      var problem = page.querySelector('.message.error, .message.warning');
      if (problem) { return { failed: problem.textContent.trim() }; }
      if (response.redirected) { return { sent: true }; }
      var invalid = page.querySelector('.form-error, .errorlist');
      return { failed: (invalid ? invalid.textContent.trim() : '') || text.failed };
    });
  }

  function sendOne(entry) {
    return fetch(entry.url, {
      method: 'POST',
      body: entry.body,
      credentials: 'same-origin',
      redirect: 'follow',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
        'X-CSRFToken': cookie('csrftoken'),
        'X-KH-Replay': '1'
      }
    }).then(judge);
  }

  // One change at a time, oldest first. Stops at the first sign of no signal and tries again
  // later; a change that cannot be applied stays on the sync page until it is dismissed.
  function send() {
    if (sending || !navigator.onLine) { return Promise.resolve(); }
    sending = true;
    var applied = 0;
    function step(entries) {
      var entry = mine(entries).filter(function (e) { return e.status === 'pending'; })[0];
      if (!entry) { return Promise.resolve(); }
      return sendOne(entry).then(function (result) {
        if (result.stop) { return null; }
        var done = result.sent ? khQueue.remove(entry.id)
          : khQueue.add(Object.assign({}, entry, { status: 'failed', message: result.failed }));
        applied += result.sent ? 1 : 0;
        return done.then(khQueue.all).then(step);
      });
    }
    return khQueue.all().then(step).catch(function () { /* no signal: try again later */ })
      .then(function () { sending = false; return refresh(); })
      .then(function () { if (applied && !onSyncPage) { location.reload(); } });
  }

  // ---- Wiring -------------------------------------------------------------------------------
  var syncNow = document.querySelector('[data-sync-now]');
  if (syncNow) { syncNow.addEventListener('click', send); }
  window.addEventListener('online', send);
  document.addEventListener('kh:connection', function () { if (onSyncPage) { refresh(); } });

  if (location.hash === '#queued') {
    var toast = document.createElement('p');
    toast.className = 'toast';
    toast.setAttribute('role', 'status');
    toast.textContent = text.queued || '';
    document.body.appendChild(toast);
    history.replaceState(null, '', location.pathname + location.search);
    setTimeout(function () { toast.remove(); }, 6000);
  }

  // Signing out with changes waiting would lose them: ask first.
  document.querySelectorAll('form[data-logout]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!navigator.onLine) {  // signing out needs the server: do not wipe the phone first
        event.preventDefault();
        window.alert(text.offlineLogout);
        return;
      }
      var ask = window.khPending > 0;
      if (ask) {
        event.preventDefault();
        if (!window.confirm(text.confirmLogout)) { return; }
      }
      // Whatever is left (failed changes, another account's) is not for the next person.
      khQueue.clear().catch(function () {}).then(function () {
        if (ask) {
          if (window.khForget) { window.khForget(); }
          form.submit();
        }
      });
    });
  });

  refresh().then(send);
})();
