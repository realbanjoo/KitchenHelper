// KitchenHelper service worker.
// It keeps the last copy of the grocery list and the plan so they open without signal, and
// keeps the app's own files. Nothing else is stored, and nothing is ever sent from here.
const PAGES = "kh-pages-v1";
const STATIC = "kh-static-v1";
const OFFLINE = "/offline/";
const KEPT_PAGE = /^\/h\/[0-9a-f-]{36}\/(groceries|plan)\/$/;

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

function pageKey(url) {
  // The grouping choice is part of the page; nothing else in the address matters.
  const group = url.searchParams.get("group");
  return url.origin + url.pathname + (group ? "?group=" + encodeURIComponent(group) : "");
}

function keepablePage(response) {
  return response.status === 200 && !response.redirected && response.type === "basic";
}

async function page(request, url) {
  const cache = await caches.open(PAGES);
  const kept = KEPT_PAGE.test(url.pathname);
  try {
    const response = await fetch(request);
    if (kept && keepablePage(response)) {
      cache.put(pageKey(url), response.clone()).catch(() => {}); // a full disk is not "offline"
    }
    return response;
  } catch (error) {
    const copy = kept ? await cache.match(pageKey(url)) : undefined;
    return copy || (await cache.match(OFFLINE)) || Response.error();
  }
}

async function staticFile(request) {
  const cache = await caches.open(STATIC);
  const copy = await cache.match(request);
  const fresh = fetch(request)
    .then((response) => {
      if (response.status === 200) {
        cache.put(request, response.clone()).catch(() => {});
      }
      return response;
    })
    .catch(() => copy || Response.error());
  return copy || fresh;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) {
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(page(request, url));
  } else if (url.pathname.startsWith("/static/")) {
    event.respondWith(staticFile(request));
  }
});
