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
      if (event.key !== 'Escape' || !menu.open) { return; }
      // A choice list that is open closes first, and keeps the focus on its own row.
      var openSub = menu.querySelector('details.submenu[open]');
      if (openSub && openSub.contains(document.activeElement)) {
        openSub.open = false;
        openSub.querySelector('summary').focus();
        return;
      }
      menu.open = false;
      menu.querySelector(':scope > summary').focus();
    });
    // Tabbing out of the menu closes it, so the open panel never covers the page being reached.
    menu.addEventListener('focusout', function (event) {
      if (menu.open && event.relatedTarget && !menu.contains(event.relatedTarget)) { menu.open = false; }
    });
    // One choice list at a time.
    menu.querySelectorAll('details.submenu').forEach(function (sub) {
      sub.addEventListener('toggle', function () {
        if (!sub.open) { return; }
        menu.querySelectorAll('details.submenu').forEach(function (other) {
          if (other !== sub) { other.open = false; }
        });
      });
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
  // Recipe form: "Add a food/step/tool" clones the last row (without script, the server adds rows).
  document.querySelectorAll('[data-formset]').forEach(function (box) {
    var rows = box.querySelectorAll('[data-row]');
    var total = box.parentNode.querySelector('input[name$="-TOTAL_FORMS"]');
    if (!rows.length || !total) { return; }
    var prefix = total.name.replace('-TOTAL_FORMS', '');
    var max = box.parentNode.querySelector('input[name="' + prefix + '-MAX_NUM_FORMS"]');
    var add = document.createElement('button');
    add.type = 'button';
    add.className = 'secondary';
    add.textContent = box.dataset.addLabel;
    var atLimit = function () { return max && Number(total.value) >= Number(max.value); };
    add.addEventListener('click', function () {
      var all = box.querySelectorAll('[data-row]');
      var old = Number(total.value) - 1;
      var next = Number(total.value);
      var copy = all[all.length - 1].cloneNode(true);
      var pattern = new RegExp('(^|[^0-9])' + prefix + '-' + old + '-', 'g');
      copy.querySelectorAll('.errorlist').forEach(function (list) { list.remove(); });
      copy.querySelectorAll('*').forEach(function (el) {
        Array.prototype.slice.call(el.attributes).forEach(function (attr) {
          if (attr.name === 'aria-invalid' || attr.name === 'aria-describedby' && !/helptext/.test(attr.value)) {
            el.removeAttribute(attr.name);
          } else if (/^(name|id|for|aria-describedby)$/.test(attr.name)) {
            el.setAttribute(attr.name, attr.value.replace(pattern, '$1' + prefix + '-' + next + '-'));
          }
        });
        if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
          if (el.type === 'checkbox') { el.checked = el.defaultChecked; } else { el.value = ''; }
        }
        if (el.tagName === 'DETAILS') { el.open = false; }
        if (el.tagName === 'LEGEND' || el.tagName === 'LABEL' && /\d/.test(el.textContent) && !el.querySelector('input')) {
          el.textContent = el.textContent.replace(/\d+/, String(next + 1));
        }
      });
      box.appendChild(copy);
      total.value = String(next + 1);
      var first = copy.querySelector('input:not([type=hidden]), textarea');
      if (first) { first.focus(); }
      add.disabled = atLimit();
    });
    box.parentNode.insertBefore(add, box.nextSibling);
  });
})();
