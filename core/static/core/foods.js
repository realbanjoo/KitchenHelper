// The saved food list: search it as you type and fill the add-stock form from the chosen food.
// The list (/h/<id>/foods.json) is kept by the service worker, so this works with no signal.
// Without this file the server search on the same page still works.
(function () {
  var box = document.querySelector('[data-add-picker]');
  var search = document.querySelector('input[name="q"]');
  if (!box || !search) { return; }
  var text = box.dataset;
  var results = box.querySelector('[data-picker-results]');
  var message = box.querySelector('[data-picker-message]');
  var own = box.querySelector('[data-picker-own]');
  var form = box.querySelector('[data-add-form]');
  var foods = [];
  var MAX_RESULTS = 8;
  box.hidden = false;

  // The same rule as the server's name matching: no case, no accents, one space.
  function normalize(value) {
    return value.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/ß/g, 'ss').split(/\s+/).filter(Boolean).join(' ');
  }

  function names(food) { return [normalize(food.name_en), normalize(food.name_fr)]; }

  function rank(food, query) {
    var best = 99;
    names(food).forEach(function (name) {
      if (!name) { return; }
      var at = name.indexOf(query);
      var score = name === query ? 0 : name.indexOf(query) === 0 ? 1
        : (' ' + name).indexOf(' ' + query) >= 0 ? 2 : at >= 0 ? 3 : 99;
      if (score < best) { best = score; }
    });
    return best;
  }

  function label(food) {
    var fr = (text.language || '').indexOf('fr') === 0;
    return (fr ? food.name_fr || food.name_en : food.name_en || food.name_fr);
  }

  function find(query) {
    return foods.filter(function (food) { return !food.always_available && rank(food, query) < 99; })
      .sort(function (a, b) { return rank(a, query) - rank(b, query) || label(a).localeCompare(label(b)); })
      .slice(0, MAX_RESULTS);
  }

  function field(name) { return form.querySelector('[name="' + name + '"]'); }

  function showMeasure(measure) {
    var level = measure === 'level';
    form.querySelector('[data-level-row]').hidden = !level;
    field('level').disabled = !level;
    form.querySelector('[data-amount-row]').hidden = level;
    field('amount').disabled = level;
    field('amount').required = !level;
  }

  function isoDate(days) {
    var date = new Date();
    date.setDate(date.getDate() + days);
    var pad = function (n) { return (n < 10 ? '0' : '') + n; };
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate());
  }

  function open(title, queueLabel) {
    form.hidden = false;
    form.querySelector('[data-add-title]').textContent = title;
    field('kh_label').value = queueLabel;
    results.textContent = '';
    message.hidden = true;
    own.hidden = true;
    var focus = field('measure_type').disabled ? field('amount') : field('measure_type');
    if (!focus.disabled && !focus.closest('[hidden]')) { focus.focus(); }
  }

  function choose(food) {
    field('food').value = String(food.id);
    field('food_name').value = '';
    field('measure_type').disabled = true;
    form.querySelector('[data-measure-row]').hidden = true;
    showMeasure(food.measure_type);
    form.querySelector('[data-unit]').textContent = food.measure_type === 'level' ? '' : '(' + food.unit + ')';
    field('amount').value = food.default_pack_size || '';
    field('location').value = food.default_location;
    field('expiry_date').value = food.default_shelf_life_days ? isoDate(food.default_shelf_life_days) : '';
    open(label(food), label(food));
  }

  function chooseOwn(name) {
    field('food').value = '';
    field('food_name').value = name;
    field('measure_type').disabled = false;
    form.querySelector('[data-measure-row]').hidden = false;
    showMeasure(field('measure_type').value);
    form.querySelector('[data-unit]').textContent = '';
    field('amount').value = '';
    field('expiry_date').value = '';
    open(name, name);
  }

  field('measure_type').addEventListener('change', function () { showMeasure(this.value); });

  function draw() {
    var query = normalize(search.value);
    results.textContent = '';
    message.hidden = true;
    own.hidden = true;
    if (!query) { return; }
    var found = find(query);
    found.forEach(function (food) {
      var item = document.createElement('li');
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'card card-link';
      button.textContent = label(food) + (food.custom ? ' · ' + (text.customLabel || '') : '');
      button.addEventListener('click', function () { choose(food); });
      item.appendChild(button);
      results.appendChild(item);
    });
    var exact = found.some(function (food) { return names(food).indexOf(query) >= 0; });
    if (!exact && !navigator.onLine) {
      message.textContent = found.length ? '' : text.offlineMessage;
      message.hidden = found.length > 0;
      own.hidden = false;
    }
  }

  own.addEventListener('click', function () { chooseOwn(search.value.trim()); });
  search.addEventListener('input', function () { draw(); });
  // The search key must not leave the page (it has no saved copy): show the results here.
  var searchForm = search.form;
  if (searchForm) {
    searchForm.addEventListener('submit', function (event) {
      if (foods.length && !navigator.onLine) { event.preventDefault(); draw(); }
    });
  }
  window.addEventListener('online', draw);
  window.addEventListener('offline', draw);

  fetch(text.foodsUrl, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
    .then(function (response) { return response.ok ? response.json() : { foods: [] }; })
    .then(function (data) { foods = data.foods || []; draw(); })
    .catch(function () { /* no list yet: the server search still works */ });
})();
