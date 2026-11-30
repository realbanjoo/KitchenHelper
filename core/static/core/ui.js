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
