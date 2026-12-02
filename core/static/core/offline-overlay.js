// Things made offline show at once as "Not sent yet" cards on the list they belong to. This is a
// reminder drawn from the queue, not a copy of the data: totals and lists update when they are sent.
// Waits for the page to load: kh-idb.js (khQueue) is loaded after the page's own scripts.
window.addEventListener('load', function () {
  var box = document.querySelector('[data-overlay]');
  if (!box || typeof khQueue === 'undefined') { return; }
  var kind = box.getAttribute('data-overlay');
  var text = box.dataset;
  var user = document.body.getAttribute('data-user') || '';

  khQueue.all().then(function (entries) {
    entries.filter(function (entry) {
      var fields = new URLSearchParams(entry.body || '');
      return String(entry.userId) === user && entry.status === 'pending' && fields.get('kh_kind') === kind;
    }).forEach(function (entry) {
      var card = document.createElement('div');
      card.className = 'card overlay-card';
      var name = document.createElement('span');
      name.className = 'stock-name';
      name.textContent = entry.label;
      var badge = document.createElement('span');
      badge.className = 'waiting-badge';
      badge.textContent = text.overlayLabel || 'Not sent yet';
      card.appendChild(name);
      card.appendChild(badge);
      box.insertBefore(card, box.firstChild);
    });
  }).catch(function () { /* nothing to show */ });
});
