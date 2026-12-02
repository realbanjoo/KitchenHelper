// Register the service worker (installable app, lists that open without signal) and keep the
// offline banner and the sign-out clean-up. Every page works without this file.
(function () {
  var banner = document.querySelector('[data-offline-banner]');

  // When this page is a saved copy, say when it is from.
  function savedText() {
    var meta = document.querySelector('meta[name="kh-saved"]');
    var moment = meta ? new Date(meta.content) : null;
    if (!moment || isNaN(moment) || !banner.dataset.saved) { return null; }
    var sameDay = moment.toDateString() === new Date().toDateString();
    var shown = moment.toLocaleString(document.documentElement.lang || undefined, sameDay
      ? { hour: '2-digit', minute: '2-digit' }
      : { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    return banner.dataset.saved.replace('@time@', shown);
  }

  function showState() {
    var offline = !navigator.onLine;
    if (banner) {
      banner.hidden = !offline;
      if (offline) {
        banner.dataset.plain = banner.dataset.plain || banner.textContent;
        banner.textContent = savedText() || banner.dataset.plain;
      }
    }
    document.dispatchEvent(new CustomEvent('kh:connection', { detail: { offline: offline } }));
  }
  window.addEventListener('online', showState);
  window.addEventListener('offline', showState);
  showState();

  // What this phone saved for the signed-in person: ticks, and the saved list and plan pages.
  function forget() {
    try {
      Object.keys(localStorage).forEach(function (key) {
        if (key.indexOf('kh-ticks:') === 0) { localStorage.removeItem(key); }
      });
    } catch (error) { /* storage may be blocked */ }
    if (!window.caches) { return; }
    caches.open('kh-pages-v1').then(function (cache) {
      return cache.keys().then(function (requests) {
        return Promise.all(requests.filter(function (request) {
          return new URL(request.url).pathname !== '/offline/';
        }).map(function (request) { return cache.delete(request); }));
      });
    }).catch(function () {});
  }

  // Signing out, or any page seen while signed out (expired session, someone else signing in),
  // forgets what was saved, so the next person never sees it.
  window.khForget = forget;
  document.querySelectorAll('form[data-logout]').forEach(function (form) {
    form.addEventListener('submit', function () {
      // Offline, signing out cannot work, and with changes waiting offline-queue.js asks first.
      if (navigator.onLine && !window.khPending) { forget(); }
    });
  });
  if (document.body.hasAttribute('data-anonymous')) { forget(); }

  if (!('serviceWorker' in navigator)) { return; }
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('/sw.js').catch(function () {});
  });
})();
