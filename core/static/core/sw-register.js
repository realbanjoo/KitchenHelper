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

  if (!('serviceWorker' in navigator)) { return; }
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('/sw.js').catch(function () {});
  });

  // Signing out forgets what was saved for this phone: the next person must not see it.
  document.querySelectorAll('form[data-logout]').forEach(function (form) {
    form.addEventListener('submit', function () {
      try {
        Object.keys(localStorage).forEach(function (key) {
          if (key.indexOf('kh-ticks:') === 0) { localStorage.removeItem(key); }
        });
      } catch (error) { /* storage may be blocked */ }
      if (navigator.serviceWorker.controller) {
        navigator.serviceWorker.controller.postMessage({ type: 'clear' });
      }
    });
  });
})();
