/* Light / dark / system theme. Loaded in the <head>, before the stylesheet, so the page never
   flashes the wrong colours. The choice lives in the kh_theme cookie (absent = follow the phone). */
(function () {
  'use strict';
  var COOKIE = 'kh_theme';
  var root = document.documentElement;

  function readChoice() {
    try {
      var match = document.cookie.match(/(?:^|;\s*)kh_theme=([^;]*)/);
      var value = match ? match[1] : '';
      return value === 'light' || value === 'dark' ? value : 'system';
    } catch (error) {
      return 'system';
    }
  }

  function writeChoice(choice) {
    try {
      var secure = location.protocol === 'https:' ? '; Secure' : '';
      var lifetime = choice === 'system' ? 'max-age=0' : 'max-age=31536000';
      document.cookie = COOKIE + '=' + (choice === 'system' ? '' : choice) +
        '; path=/; ' + lifetime + '; SameSite=Lax' + secure;
    } catch (error) { /* cookies blocked: the choice lasts for this page only */ }
  }

  // The browser bar follows the chosen theme; "system" puts the page's own metas back.
  function syncBarColour(choice) {
    var metas = document.querySelectorAll('meta[name="theme-color"]');
    metas.forEach(function (meta) {
      if (!meta.dataset.khContent) {
        meta.dataset.khContent = meta.getAttribute('content');
        meta.dataset.khMedia = meta.getAttribute('media') || '';
      }
      if (choice === 'system') {
        meta.setAttribute('content', meta.dataset.khContent);
        meta.setAttribute('media', meta.dataset.khMedia);
      } else {
        var colour = getComputedStyle(root).getPropertyValue('--header').trim();
        if (colour) { meta.setAttribute('content', colour); }
        meta.setAttribute('media', 'all');
      }
    });
  }

  function apply(choice) {
    if (choice === 'system') { root.removeAttribute('data-theme'); } else { root.setAttribute('data-theme', choice); }
  }

  function markCurrent(choice) {
    document.querySelectorAll('[data-theme-choice]').forEach(function (button) {
      if (button.value === choice) { button.setAttribute('aria-current', 'true'); } else { button.removeAttribute('aria-current'); }
    });
  }

  apply(readChoice()); // before the first paint

  document.addEventListener('DOMContentLoaded', function () {
    // A saved copy of a page carries the theme it was saved with: the cookie on this phone wins.
    var choice = readChoice();
    apply(choice);
    markCurrent(choice);
    syncBarColour(choice);
  });

  document.addEventListener('click', function (event) {
    var button = event.target instanceof Element ? event.target.closest('[data-theme-choice]') : null;
    if (!button) { return; }
    event.preventDefault();
    var choice = button.value;
    writeChoice(choice);
    apply(choice);
    markCurrent(choice);
    syncBarColour(choice);
  });
})();
