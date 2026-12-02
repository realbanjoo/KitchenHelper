/* Small progressive enhancements. Every page works without this file. */
(function () {
  var script = document.currentScript;
  var text = script ? script.dataset : {};

  // Show / hide button next to every password field.
  document.querySelectorAll('input[type="password"]').forEach(function (input) {
    var wrapper = document.createElement('div');
    wrapper.className = 'password-field';
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);
    var toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'quiet';
    toggle.textContent = text.show || 'Show';
    toggle.addEventListener('click', function () {
      var hidden = input.type === 'password';
      input.type = hidden ? 'text' : 'password';
      toggle.textContent = hidden ? (text.hide || 'Hide') : (text.show || 'Show');
    });
    wrapper.appendChild(toggle);
  });

  // "Tick all" on the grocery checklist (the button is hidden until this runs).
  document.querySelectorAll('[data-tick-all]').forEach(function (button) {
    button.hidden = false;
    button.addEventListener('click', function () {
      var form = button.closest('form');
      form.querySelectorAll('input[type="checkbox"][name^="buy_"]').forEach(function (box) {
        box.checked = true;
      });
      form.dispatchEvent(new Event('change', { bubbles: true }));  // so the ticks are kept too
    });
  });

  // Offline grocery list: ticks are kept on this phone, saving waits for a connection.
  document.querySelectorAll('form[data-offline-form]').forEach(function (form) {
    var signature = form.querySelector('input[name="lines"]');
    var prefix = 'kh-ticks:' + location.pathname + ':';
    var key = prefix + (signature ? signature.value : '');
    var boxes = form.querySelectorAll('input[type="checkbox"][name^="buy_"]');
    var submit = form.querySelector('button[type="submit"]');
    var note = form.querySelector('[data-offline-note]');
    var store = function (action) {
      try { return action(window.localStorage); } catch (error) { return null; }
    };

    store(function (storage) {
      Object.keys(storage).forEach(function (other) {
        if (other.indexOf(prefix) === 0 && other !== key) { storage.removeItem(other); }
      });
      var saved = JSON.parse(storage.getItem(key) || '[]');
      boxes.forEach(function (box) { if (saved.indexOf(box.name) >= 0) { box.checked = true; } });
    });
    form.addEventListener('change', function () {
      var ticked = [];
      boxes.forEach(function (box) { if (box.checked) { ticked.push(box.name); } });
      store(function (storage) { storage.setItem(key, JSON.stringify(ticked)); });
    });
    // Ticks are not removed on save: a failed save must not lose them. A successful save changes
    // the list, so its signature changes and these ticks are dropped on the next load above.

    var connection = function (offline) {
      if (submit) { submit.disabled = offline; }
      if (note) { note.hidden = !offline; }
    };
    document.addEventListener('kh:connection', function (event) { connection(event.detail.offline); });
    connection(!navigator.onLine);
  });

  // Copy button for the invite link.
  document.querySelectorAll('[data-copy-target]').forEach(function (button) {
    var field = document.getElementById(button.dataset.copyTarget);
    var label = button.textContent;
    button.addEventListener('click', function () {
      field.select();
      var done = function () {
        button.textContent = text.copied || 'Copied';
        setTimeout(function () { button.textContent = label; }, 2000);
      };
      if (navigator.clipboard) {
        navigator.clipboard.writeText(field.value).then(done, function () { document.execCommand('copy'); done(); });
      } else {
        document.execCommand('copy');
        done();
      }
    });
  });

  // Share button (opens WhatsApp, Messages and so on) only where the browser supports it.
  document.querySelectorAll('[data-share-target]').forEach(function (button) {
    if (!navigator.share) { return; }
    button.hidden = false;
    button.addEventListener('click', function () {
      var field = document.getElementById(button.dataset.shareTarget);
      navigator.share({ title: button.dataset.shareTitle, url: field.value }).catch(function () {});
    });
  });
})();
