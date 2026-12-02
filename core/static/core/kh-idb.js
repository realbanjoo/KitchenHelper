// The list of changes saved on this phone while there was no signal. Used by the service worker
// (which saves them) and by the pages (which show and send them). IndexedDB, because the worker
// cannot use localStorage.
var khQueue = (function () {
  var NAME = 'kh-offline';
  var STORE = 'queue';

  function open() {
    return new Promise(function (resolve, reject) {
      var request = indexedDB.open(NAME, 1);
      request.onupgradeneeded = function () { request.result.createObjectStore(STORE, { keyPath: 'id' }); };
      request.onsuccess = function () { resolve(request.result); };
      request.onerror = function () { reject(request.error); };
    });
  }

  function run(mode, action) {
    return open().then(function (db) {
      return new Promise(function (resolve, reject) {
        var transaction = db.transaction(STORE, mode);
        var request = action(transaction.objectStore(STORE));
        transaction.oncomplete = function () { db.close(); resolve(request ? request.result : undefined); };
        transaction.onerror = function () { db.close(); reject(transaction.error); };
        transaction.onabort = transaction.onerror;
      });
    });
  }

  return {
    // entry: {id, userId, url, body, label, queuedAt, status: 'pending' | 'failed', message}
    add: function (entry) { return run('readwrite', function (store) { return store.put(entry); }); },
    all: function () {
      return run('readonly', function (store) { return store.getAll(); }).then(function (entries) {
        return (entries || []).sort(function (a, b) { return a.queuedAt - b.queuedAt; });
      });
    },
    remove: function (id) { return run('readwrite', function (store) { return store.delete(id); }); },
    clear: function () { return run('readwrite', function (store) { return store.clear(); }); }
  };
})();
