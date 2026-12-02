// Register the service worker (installable app, lists that open without signal) and keep the
// offline banner and the sign-out clean-up. Every page works without this file.
(function () {
  var banner = document.querySelector('[data-offline-banner]');

  function showState() {
    var offline = !navigator.onLine;
    if (banner) { banner.hidden = !offline; }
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
  document.querySelectorAll('form[data-logout]').forEach(function (form) {
    form.addEventListener('submit', forget);
  });
  if (document.body.hasAttribute('data-anonymous')) { forget(); }

  if (!('serviceWorker' in navigator)) { return; }
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('/sw.js').catch(function () {});
  });
})();
