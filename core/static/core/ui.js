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

  // "Tick all" / "Untick all" and the live count on the grocery checklist (hidden until this runs).
  document.querySelectorAll('form.shop-form').forEach(function (form) {
    var boxes = function () { return form.querySelectorAll('input[type="checkbox"][name^="buy_"]'); };
    var count = form.querySelector('[data-tick-count]');
    var update = function () {
      if (!count) { return; }
      var all = boxes();
      var ticked = Array.prototype.filter.call(all, function (box) { return box.checked; }).length;
      var text = (count.dataset.template || '@n@ of @total@ ticked')
        .replace('@n@', ticked).replace('@total@', all.length);
      if (count.textContent !== text) { count.textContent = text; }
    };
    var setAll = function (value) {
      boxes().forEach(function (box) { box.checked = value; });
      form.dispatchEvent(new Event('change', { bubbles: true }));  // so the ticks are kept too
    };
    form.querySelectorAll('[data-tick-all]').forEach(function (button) {
      button.hidden = false;
      button.addEventListener('click', function () { setAll(true); });
    });
    form.querySelectorAll('[data-untick-all]').forEach(function (button) {
      button.hidden = false;
      button.addEventListener('click', function () { setAll(false); });
    });
    form.addEventListener('change', update);
    window.addEventListener('pageshow', update);
    update();
  });

  // A form that asks for it warns before leaving with unsaved changes.
  document.querySelectorAll('form[data-dirty-guard]').forEach(function (form) {
    var dirty = false;
    form.addEventListener('input', function () { dirty = true; });
    form.addEventListener('submit', function () { dirty = false; });
    window.addEventListener('beforeunload', function (event) {
      if (dirty) { event.preventDefault(); event.returnValue = ''; }
    });
  });

  // After a failed save, the error summary takes focus so it is read first.
  var summary = document.querySelector('.form-error[tabindex="-1"]');
  if (summary) { summary.focus(); }

  // The menu closes on an outside tap or Escape.
  document.querySelectorAll('details.menu').forEach(function (menu) {
    document.addEventListener('click', function (event) {
      if (menu.open && !menu.contains(event.target)) { menu.open = false; }
    });
    menu.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && menu.open) {
        menu.open = false;
        menu.querySelector('summary').focus();
      }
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

    // Offline, the save button stays focusable but inactive (aria-disabled), so its explanation
    // can be reached; the note is a live region whose text appears only offline.
    var connection = function (offline) {
      if (submit) {
        if (offline) {
          submit.setAttribute('aria-disabled', 'true');
          if (note) { submit.setAttribute('aria-describedby', note.id); }
        } else {
          submit.removeAttribute('aria-disabled');
          submit.removeAttribute('aria-describedby');
        }
      }
      if (note) { note.textContent = offline ? (note.dataset.text || '') : ''; }
    };
    form.addEventListener('submit', function (event) {
      if (submit && submit.getAttribute('aria-disabled') === 'true') { event.preventDefault(); }
    });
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
