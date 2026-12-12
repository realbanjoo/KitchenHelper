// KitchenHelper service worker.
// It keeps a copy of the household pages (stock, recipes, plan, groceries, tools, more and the
// pages one tap away) so the app opens without signal, plus the app's own files. The network
// always comes first: online you see the latest page and its copy is refreshed. Nothing is ever
// sent from here.
importScripts("/static/core/kh-idb.js"); // khQueue: the changes saved while offline

const PAGES = "kh-pages-v1";
const STATIC = "kh-static-v1";
const OFFLINE = "/offline/";
const HOUSEHOLDS = "/households/";
const MAX_PAGES = 300; // oldest copies go first
const SAVED_PAGE =
  /^\/(households\/|sync\/|h\/[0-9a-f-]{36}\/(stock|recipes|plan|groceries|tools|more)(\/.*)?)$/;
// The household's saved food list (see inventory FoodsJsonView): kept like a page, used offline.
const FOODS_LIST = /^\/h\/[0-9a-f-]{36}\/foods\.json$/;
// Pages that create or change who is in the household, or hold one-off links, are never saved.
const NEVER_SAVED = /\/(new|add|create|edit|copy|invite|leave|join|review)(\/|$)/;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(PAGES).then((cache) => cache.add(OFFLINE)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(names.filter((name) => name !== PAGES && name !== STATIC).map((n) => caches.delete(n)))
      )
      .then(() => self.clients.claim())
  );
});

// A signed-out phone must not keep the last person's pages.
self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "clear") {
    event.waitUntil(clearPages());
  }
});

function clearPages() {
  return caches.open(PAGES).then((cache) =>
    cache.keys().then((requests) =>
      Promise.all(requests.filter((r) => new URL(r.url).pathname !== OFFLINE).map((r) => cache.delete(r)))
    )
  );
}

// Pages that create or change things, kept because the change can be saved offline. Plan "add"
// is one page per kind (?kind=cook or ?kind=prep).
const SAVED_FORMS =
  /^\/h\/[0-9a-f-]{36}\/(stock\/add\/|stock\/food\/new\/|stock\/\d+\/edit\/|plan\/add\/|plan\/\d+\/edit\/|recipes\/new\/|recipes\/\d+\/(edit|delete)\/)$/;
const PLAN_KINDS = ["cook", "prep"];

function isSavedPage(url) {
  if (SAVED_FORMS.test(url.pathname)) {
    const names = [...url.searchParams.keys()];
    if (!url.pathname.endsWith("/plan/add/")) {
      return names.length === 0;
    }
    return names.length === 0 || (names.length === 1 && PLAN_KINDS.includes(url.searchParams.get("kind")));
  }
  if (!SAVED_PAGE.test(url.pathname) || NEVER_SAVED.test(url.pathname)) {
    return false;
  }
  // A page with any other query (a search, say) is not the page itself: do not save it.
  // "item" picks the line shown beside a list on a wide screen; "fragment" is that pane alone.
  return [...url.searchParams.keys()].every((name) => ["group", "item", "fragment"].includes(name));
}

function pageKey(url) {
  // The grouping choice is part of the page; nothing else in the address matters.
  const group = url.searchParams.get("group");
  const kind = url.pathname.endsWith("/plan/add/") ? url.searchParams.get("kind") : null;
  if (url.searchParams.get("fragment") === "1") {
    // The pane of one line is its own saved copy, so a line seen once opens without signal.
    return url.origin + url.pathname + "?fragment=1&item=" + encodeURIComponent(url.searchParams.get("item") || "");
  }
  return (
    url.origin +
    url.pathname +
    (group ? "?group=" + encodeURIComponent(group) : "") +
    (kind ? "?kind=" + encodeURIComponent(kind) : "")
  );
}

function isHtml(response) {
  return (response.headers.get("content-type") || "").startsWith("text/html");
}

function keepablePage(response) {
  return (
    response.status === 200 && !response.redirected && response.type === "basic" && isHtml(response)
  );
}

// The copy that is saved: no flash messages (they must never come back), and the time it is from.
async function savedCopy(response) {
  const text = (await response.text())
    .replace(/<ul class="messages">[\s\S]*?<\/ul>/, "")
    .replace("<head>", '<head>\n<meta name="kh-saved" content="' + new Date().toISOString() + '">');
  return new Response(text, { status: 200, headers: response.headers });
}

async function save(cache, url, response) {
  try {
    const key = pageKey(url);
    await cache.delete(key); // so the fresh copy counts as the newest
    await cache.put(key, await savedCopy(response));
    const keys = await cache.keys();
    const old = keys.filter((r) => new URL(r.url).pathname !== OFFLINE).slice(0, Math.max(keys.length - MAX_PAGES, 0));
    await Promise.all(old.map((r) => cache.delete(r)));
  } catch (error) {
    // A full disk is not "offline": the live page is still served.
  }
}

// The Stock page with filters, grouping or a search in its address is never saved itself (it
// would replace the plain page); without signal the saved plain page opens instead.
const STOCK_PAGE = /^\/h\/[0-9a-f-]{36}\/stock\/$/;

async function fallback(cache, url) {
  let key = isSavedPage(url) ? pageKey(url) : undefined;
  if (!key && STOCK_PAGE.test(url.pathname)) {
    key = url.origin + url.pathname;
  }
  const copy = key ? await cache.match(key) : undefined;
  if (copy) {
    return copy;
  }
  if (url.pathname === "/") {
    // The installed app opens "/": show the saved list of households.
    const list = await cache.match(url.origin + HOUSEHOLDS);
    if (list) {
      return list;
    }
  }
  return (await cache.match(OFFLINE)) || Response.error();
}

async function page(request, url, waitUntil) {
  const cache = await caches.open(PAGES);
  try {
    const response = await fetch(request);
    if (isSavedPage(url) && keepablePage(response)) {
      waitUntil(save(cache, url, response.clone())); // cloned now, before the page reads it
    }
    return response;
  } catch (error) {
    return fallback(cache, url);
  }
}

// The detail pane of one line, fetched by master-detail.js on a wide screen. Kept like a page, so
// a line looked at once opens without signal; a line never seen is an error (the script then
// does a normal navigation, which shows the saved list).
async function paneFragment(request, url, waitUntil) {
  const cache = await caches.open(PAGES);
  try {
    const response = await fetch(request);
    if (isSavedPage(url) && keepablePage(response)) {
      waitUntil(save(cache, url, response.clone()));
    }
    return response;
  } catch (error) {
    return (await cache.match(pageKey(url))) || Response.error();
  }
}

async function foodsList(request, waitUntil) {
  const cache = await caches.open(PAGES);
  try {
    const response = await fetch(request);
    const json = (response.headers.get("content-type") || "").includes("application/json");
    if (response.status === 200 && !response.redirected && json) {
      // Only a real list is kept (never a sign-in page), as the newest copy.
      const copy = response.clone(); // cloned now, before the page reads it
      waitUntil(cache.delete(request.url).then(() => cache.put(request.url, copy)).catch(() => {}));
    }
    return response;
  } catch (error) {
    return (await cache.match(request.url)) || Response.error();
  }
}

async function staticFile(request, waitUntil) {
  const cache = await caches.open(STATIC);
  const copy = await cache.match(request);
  const fresh = fetch(request)
    .then((response) => {
      if (response.status === 200) {
        waitUntil(cache.put(request, response.clone()).catch(() => {}));
      }
      return response;
    })
    .catch(() => copy || Response.error());
  return copy || fresh;
}

// A quick action sent without signal is kept on the phone and sent later (see offline-queue.js).
// Only forms that ask for it (kh_queue) are kept; every other failure is the browser's own.
const QUEUEABLE_POST = /^\/h\/[0-9a-f-]{36}\//;

function safeNext(next) {
  const ok = next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\");
  return ok ? next : "/";
}

function newId() {
  if (crypto.randomUUID) { return crypto.randomUUID(); }
  // A version 4 id, so the server accepts it (it ignores anything that is not a UUID).
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    return (c === "x" ? r : (r % 4) + 8).toString(16);
  });
}

async function sendOrKeep(request) {
  const copy = request.clone();
  try {
    return await fetch(request);
  } catch (error) {
    const fields = new URLSearchParams(await copy.text());
    if (fields.get("kh_queue") !== "1") {
      return Response.error();
    }
    const id = fields.get("kh_request_id") || newId();
    fields.set("kh_request_id", id); // the id travels with the change, so sending twice is safe
    try {
      await khQueue.add({
        id: id,
        userId: fields.get("kh_user") || "",
        url: new URL(request.url).pathname,
        body: fields.toString(),
        label: fields.get("kh_label") || "",
        queuedAt: Date.now(),
        status: "pending",
        message: "",
      });
    } catch (storageError) {
      return Response.error(); // not kept: say so rather than pretend
    }
    return Response.redirect(safeNext(fields.get("kh_next")) + "#queued", 303);
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }
  if (request.method === "POST" && request.mode === "navigate" && QUEUEABLE_POST.test(url.pathname)) {
    event.respondWith(sendOrKeep(request));
    return;
  }
  if (request.method !== "GET") {
    return;
  }
  if (FOODS_LIST.test(url.pathname)) {
    event.respondWith(foodsList(request, (work) => event.waitUntil(work)));
    return;
  }
  if (url.searchParams.get("fragment") === "1" && SAVED_PAGE.test(url.pathname)) {
    event.respondWith(paneFragment(request, url, (work) => event.waitUntil(work)));
    return;
  }
  const prefetch = request.headers.get("X-KH-Prefetch") === "1";
  if (request.mode === "navigate" || prefetch) {
    event.respondWith(page(request, url, (work) => event.waitUntil(work)));
  } else if (url.pathname.startsWith("/static/")) {
    event.respondWith(staticFile(request, (work) => event.waitUntil(work)));
  }
});
