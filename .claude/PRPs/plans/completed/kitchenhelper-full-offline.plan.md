# Plan: Fully offline mode (read everywhere, queued quick actions)

## Summary
Phase 7 made the grocery list and plan open offline. This plan finishes the job in two parts.
**Part A** saves every main page of a household (stock, recipes, plan, groceries, more, the
action forms) so the tabs, the menu and the installed app work without signal. **Part B** lets the
quick actions work offline: they are saved on the phone, shown as "waiting", and sent in order when
the connection returns, safely (never applied twice) and with a clear report when one cannot be
applied any more.

## User Story
As a household member in a shop or a cellar with no signal, I want to move around the app and
tick off what I used, bought or cooked, so that my stock and plan are right when I am back online.

## Problem → Solution
Only two URLs are saved, the installed app opens `/` (offline page), every other page and every
action fails offline. → All main pages are saved and refreshed in the background; actions that
fail for lack of signal are queued, replayed once, and reported.

## Decisions taken (from the user)
- **Scope: read everywhere + all quick actions queued.** (Not creating things.)
- **Freshness: network first, pages refreshed whenever online, and the pages one tap away are
  pre-fetched in the background** so a tab never visited still opens offline.

## Metadata
- **Complexity**: XL. Split into Part A and Part B, one commit (or PR) each; A ships alone.
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`, Phase 7 follow-up (offline mode)
- **Estimated Files**: ~30 (Part A ~10, Part B ~20)

---

## UX Design

### Before
```
Offline: Groceries/Plan open (if visited). Tabs Stock/Recipes/More -> offline page.
App icon opens "/" -> offline page. Every action -> browser error, work lost.
```

### After
```
Offline: every tab, recipe, "Use / Move / Discard / Done / Cooked" page opens.
Banner: "You are offline. Showing the copy saved 14:32."
Tap "Use 200 ml" -> "Saved on your phone. It will be sent when you are back online."
  back on the list, that row shows "Waiting to be sent".
Top of every page:  "2 changes waiting to be sent · Review"
Back online: changes are sent in order, quietly; a short report only if one failed:
  "Discard Milk: this item no longer exists.  [Dismiss]"
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Menu/tabs offline | offline page | open saved pages | Needs pre-fetch |
| App icon offline | offline page | saved household list, then the household | `start_url` stays `/` |
| Use/move/discard, plan done/eat/cook/remove, tool toggle/remove, save shopping offline | error | queued, row marked "Waiting" | Saved copy is not patched locally; only a "Waiting" mark |
| Reconnect | nothing | automatic send, report on failure | Also on app open and a "Send now" button |
| Sign out with waiting changes | clears silently | asks to confirm (changes would be lost) | |
| A saved page after a save | showed old flash messages | flash messages never saved | |

---

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `core/static/core/sw.js`, `sw-register.js`, `ui.js` | Current worker (two kept pages, stale-while-revalidate static, clear on sign out) and the tick store |
| P0 | `core/views.py`, `core/urls.py` | `service_worker`, `offline`, `manifest` (`start_url: "/"`) |
| P0 | `core/middleware.py`, `kitchenhelper/settings.py` (MIDDLEWARE, no `ATOMIC_REQUESTS`) | Where the duplicate guard goes |
| P0 | `core/templates/base.html`, `households/templates/households/_tabs.html`, `households/list.html` | Menu, banner, tabs, household list |
| P0 | `inventory/views.py` (`ItemView`, `StockUseView`, move, discard), `inventory/templates/inventory/form_page.html` | One shared form page for the stock actions |
| P0 | `plans/templates/plans/_item.html`, `plans/cook_views.py`, `plans/views.py` (~213 `confirm.html`) | Plan actions: done is an inline form, eat/cook/remove are pages |
| P0 | `inventory/templates/inventory/tools.html` | Tool toggle/remove inline forms |
| P0 | `groceries/views.py` (`signature` check), `groceries/templates/groceries/list.html` | Shopping save, stale-list conflict |
| P1 | `households/templates/households/confirm.html` | Generic confirm page, shared with leave/demote: must not be queueable by default |
| P1 | `tests/e2e/test_offline.py`, `tests/e2e/conftest.py`, `tests/core/test_views.py` | Patterns to extend |
| P1 | `docs/design-direction.md` | Required before template/CSS changes |

## External Documentation
| Topic | Takeaway |
|---|---|
| Service worker `fetch` on POST navigations | The worker can `catch` a network error, store the request, and answer with `Response.redirect(url, 303)` so the page moves on |
| Background Sync API | Chromium only, absent on iOS Safari. **Not used**: replay runs from the page (on `online`, on page load, and a button) |
| IndexedDB | Available in worker and page; use for the queue (localStorage is not available in workers) |
| Django `messages` | Iterating the storage marks messages as used; `len()`/truthiness does not |
| Django CSRF | Token in a saved form stays valid while the CSRF cookie secret is unchanged; send `X-CSRFToken` from the cookie on replay |

---

## Patterns to Mirror
- **Progressive enhancement / no-JS pages work** (`ui.js`): the queue only adds behaviour.
- **Service-layer rules are untouched**: replay is an ordinary POST to the same view, so `check_access`, validation and atomic services all still apply. No new business code paths.
- **Hidden-field includes + stable names** like `buy_f_<pk>`: new hidden fields `kh_request_id`, `kh_label`, `kh_next`, `kh_user` live in one include `core/_offline_fields.html` used by every queueable form.
- **Management of translated strings**: `makemessages --no-obsolete --no-location`, hand-written French, translations test.
- **Tests first**, markers `unit|integration|e2e`, `Client`, shared Chromium for e2e (see `tests/e2e/test_offline.py`).

---

## Design

### Part A: read everywhere
1. **Which pages are saved.** A response is saved when: GET, same origin, `status 200`, not redirected, `Content-Type` HTML, path matches `^/(households/|h/<uuid>/(stock|recipes|plan|groceries|tools|more)(/.*)?)$` and is not an add/new/create/edit/invite/leave/join page (exclusion regex `(/new/|/add/|/create/|/edit/|/invite|/leave|/join)`), plus the sync page (Part B). Never `/accounts/`, `/admin/`.
2. **Key.** Path plus only the query parameters that change content (`group`, `q` for recipe search is NOT kept, so `?q=` pages are not saved).
3. **Saved copy is rewritten by the worker** before it is stored: remove `<ul class="messages">…</ul>` (a flash message must never come back), and insert `<meta name="kh-saved" content="<ISO time>">` so the banner can say when the copy is from.
4. **Eviction.** `PAGES` is trimmed to `MAX_PAGES = 300`, oldest first (`cache.keys()` is insertion order). Replacing a page deletes then re-adds it so it counts as newest.
5. **Pre-fetch.** After a household page loads online, `offline-prefetch.js` collects `a[href]` in `.tabs` and `main` matching the *prefetch allowlist* (the saved-page regex restricted to: tabs, `stock/<id>/(used|move|discard)/`, `plan/<id>/(cook|eat|remove)/`, `recipes/<id>/`, `stock/history/`, `tools/`, `more/`), skips URLs saved less than 15 minutes ago (timestamp in the saved copy's `kh-saved` meta, read from the cache), and fetches them two at a time on `requestIdleCallback`, at most 60 per page load, with header `X-KH-Prefetch: 1`. Skipped when `navigator.connection.saveData` is true.
6. **Server side of pre-fetch.** A request with `X-KH-Prefetch: 1` must not consume flash messages: `base.html` iterates `messages` only when `not request.kh_prefetch` (set by a tiny middleware). Prefetch GETs have no side effects (all GET views are read-only; add a test that scans the URL allowlist).
7. **Navigation offline.** The worker answers offline navigations to `/` and `/households/` with the saved `/households/` copy; on any miss, the offline page. `start_url` stays `/`.
8. **Offline page** (standalone, no personal data) additionally says which pages are saved, by reading cache keys in a few lines of JS (only the path shape, no names).
9. **Banner** now reads the `kh-saved` meta: "You are offline. Showing the copy saved 14:32." (time formatted with `Intl`, user's locale).

### Part B: queued quick actions
**Queueable actions (allowlist, by URL name):**
`inventory:used`, `inventory:move`, `inventory:discard`, `plans:done`, `plans:eat`, `plans:cook`, `plans:delete`, `inventory:tool_toggle`, `inventory:tool_remove`, `groceries:list` (save shopping).
Everything else (creating or editing stock, plan items, recipes, households, accounts) stays online-only.

**Capture (service worker).** A queueable form carries hidden fields from `core/_offline_fields.html`: `kh_queue=1`, `kh_request_id` (set to `crypto.randomUUID()` by a 6-line submit handler, so even a normal online submit has an id), `kh_label` (human text, translated), `kh_next` (list page to return to), `kh_user` (user pk). When a POST navigation to a household path carrying `kh_queue=1` fails with a network error, the worker stores `{id, userId, url, body, label, queuedAt, status:"pending"}` in IndexedDB (`kh-offline`, store `queue`) and answers `303 -> kh_next` (validated as a same-origin path). No JS on the page is needed for capture, so it also covers connections that claim to be online but are dead.

**Pending marks.** `offline-queue.js` (page) reads the queue; `form[action=url]` and `a[href=url]` that match a pending entry get `aria-disabled`, a `.badge` "Waiting to be sent". Base shows `<a class="offline-pending" data-offline-pending hidden>N changes waiting to be sent · Review</a>` linking to `/sync/`.

**Sync page** `/sync/` (`core:sync`, saved like other pages): lists queue entries (label, time, status, message) with "Send now" and per-entry "Discard"/"Dismiss". Rendered by JS from IndexedDB; server template only provides the shell and translated strings.

**Replay (page).** On `online`, on every page load while online, and on "Send now", entries of the current user (`kh_user` equals `<body data-user>`) are sent **one at a time in queue order**: `fetch(url, {method:"POST", body, headers:{Content-Type: urlencoded, X-CSRFToken: cookie csrftoken, X-KH-Replay:1}, credentials:"same-origin", redirect:"follow"})`.
Outcome classification from the final response:
- network error: stop, leave everything pending (try later);
- final URL is the login page, or 403: stop, status `signin`: "Sign in again to send your changes";
- `X-KH-Duplicate: 1`: already applied, drop the entry;
- 2xx/3xx with no `.message.error`/`.message.warning` in the page and a changed URL (a redirect happened): success, drop;
- otherwise (404, 409, re-rendered form, warning, error message): status `failed` with the message text, kept for the user to read and discard; later entries still go.
The grocery save needs no special case: a changed list makes the server answer with the "Your list changed" warning, which is classed `failed`.

**Never twice.** New model `core.ProcessedRequest(user FK, request_id UUID, created_at)`, unique `(user, request_id)`. Middleware (after authentication): for an authenticated POST with a valid `kh_request_id`, run the rest of the request inside `transaction.atomic()` after inserting the row; on `IntegrityError` return a duplicate response (`303 -> kh_next` or `200` + `X-KH-Duplicate: 1` when `X-KH-Replay` is set); on a 5xx response call `transaction.set_rollback(True)` so a retry can run. Rows older than 14 days are deleted opportunistically (about 1 in 50 inserts).

**Sign out.** A form submit handler on `form[data-logout]` checks the queue; if entries exist, `confirm()` ("N changes have not been sent and will be lost. Sign out anyway?"); on yes, the queue is cleared with the saved pages and ticks.

**Known limits (documented, not hidden).** Replayed actions are stamped with the time they are sent (history, "added today" defaults). Saved pages show data as of the last visit; only a "Waiting" mark is added locally. Two members acting on the same item offline: the second to sync may be refused (reported).

---

## Files to Change
| File | Action | Why |
|---|---|---|
| `core/static/core/sw.js` | UPDATE | Saved-page rules, rewrite (strip messages, add saved meta), eviction, offline `/`, POST capture |
| `core/static/core/kh-idb.js` | CREATE | Tiny IndexedDB helper shared by worker (`importScripts`) and page |
| `core/static/core/offline-prefetch.js` | CREATE | Background pre-fetch of the pages one tap away |
| `core/static/core/offline-queue.js` | CREATE | Request ids, pending marks, replay, sign-out confirm, sync page rendering |
| `core/static/core/sw-register.js` | UPDATE | Banner with saved time; clear also empties the queue on confirm |
| `core/static/core/app.css` | UPDATE | `.offline-pending`, `.badge` reuse, sync page list |
| `core/templates/base.html` | UPDATE | Pending link, `data-user`, prefetch-safe messages, script tags |
| `core/templates/core/_offline_fields.html` | CREATE | Hidden fields include |
| `core/templates/core/sync.html` | CREATE | Sync page shell |
| `core/templates/core/offline.html` | UPDATE | Mention saved pages |
| `core/views.py`, `core/urls.py` | UPDATE | `sync` view |
| `core/models.py`, `core/migrations/0001_initial.py` | CREATE | `ProcessedRequest` (core has no models yet: add `models` module, `apps.py` is present) |
| `core/middleware.py` | UPDATE | `PrefetchMiddleware`, `ProcessedRequestMiddleware` |
| `kitchenhelper/settings.py` | UPDATE | Middleware order (after `AuthenticationMiddleware`) |
| `inventory/templates/inventory/form_page.html`, `tools.html` | UPDATE | Include fields (`data-offline-queue` forms) |
| `plans/templates/plans/_item.html`, `eat.html`, `cook.html` | UPDATE | Same |
| `households/templates/households/confirm.html` | UPDATE | Optional `offline_queue` flag, off by default; on for plan remove only |
| `groceries/templates/groceries/list.html` | UPDATE | Include fields |
| `inventory/views.py`, `plans/views.py`, `plans/cook_views.py` | UPDATE | Pass `offline_next`, `offline_label` to the templates |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | New strings |
| `docs/operations.md`, `docs/development.md`, PRD | UPDATE | What works offline, limits, how to add a queueable action |
| Tests | see below | |

## NOT Building
- Creating or editing offline: add stock, add or edit plan items, recipes, households, invitations, accounts.
- Background Sync API, push, or any send while the app is closed.
- Patching the saved page's numbers locally (only the "Waiting" mark).
- Automatic merging of two people's offline changes (conflicts are reported, not merged).
- Offline search (`?q=` pages) and the admin site.
- Barcode scanning and the catalog Git push (still deferred).

---

## Step-by-Step Tasks

### Part A

**A1. Failing tests** (see Testing Strategy: worker rules, middleware, template flags).

**A2. Worker saved-page rules.** Replace `KEPT_PAGE` with the path allowlist/exclusion regexes (constants at the top, mirrored in `docs/development.md`). Rewrite HTML before `cache.put` (strip messages, add `kh-saved` meta), trim to `MAX_PAGES`, answer offline `/` and `/households/` from the saved household list.
- GOTCHA: only `response.status === 200 && !response.redirected && response.type === "basic"` and `content-type` starts with `text/html`. Clone before reading. `cache.put` failures are swallowed (already the case).
- VALIDATE: e2e A-journey.

**A3. Prefetch.** `offline-prefetch.js` (deferred, only when `body[data-user]` and online): collects links, filters with the allowlist, fetches two at a time with `X-KH-Prefetch: 1`. `PrefetchMiddleware` sets `request.kh_prefetch`; `base.html` skips message iteration for it.
- GOTCHA: `{% if messages and not request.kh_prefetch %}` (truthiness does not consume). Prefetch must never fire for a page that has a flash message pending... not needed: the guard above protects it.
- VALIDATE: integration test: queue a message, GET with the header, then GET without: message still shown once.

**A4. Banner with saved time.** `sw-register.js` reads `meta[name=kh-saved]`, shows "…saved 14:32" through a `data-` translated template string.

**A5. Offline page copy and e2e.** Update `offline.html` text; extend `tests/e2e/test_offline.py` or add `test_offline_navigation.py`: sign in, visit Stock, wait for prefetch, go offline, tap every tab, open a stock row's "Use" page, open `/`.

### Part B

**B1. Failing tests** (middleware duplicate guard, template allowlist, e2e queue journeys).

**B2. `ProcessedRequest` model + migration + middleware.** `class ProcessedRequest(models.Model)` with `UniqueConstraint(fields=["user","request_id"])`. Middleware per Design. Use `settings.AUTH_USER_MODEL`.
- GOTCHA: new table only, so no PostgreSQL deferred-trigger issue. Keep the middleware cheap: return early unless `request.method == "POST"` and `kh_request_id` is a valid UUID and the user is authenticated.
- VALIDATE: duplicate POST with the same id calls the service once; a 500 releases the id; cleanup deletes old rows.

**B3. Hidden fields include and view context.** `_offline_fields.html` takes `label`, `next`; `user.pk` from `request.user`. Views pass `offline_label`/`offline_next`; templates opt in with `{% include %}` plus `data-offline-queue` on the form. A test lists every `<form method=post>` rendered by the app's household pages and asserts that exactly the allowlisted URL names carry the fields.

**B4. Worker capture** (`sw.js`, `kh-idb.js`): POST navigation with body containing `kh_queue=1` and a network error -> IndexedDB put, `303` to `kh_next`. Non-queueable POSTs untouched.

**B5. Page queue** (`offline-queue.js`): request id on submit, pending marks, pending link, replay loop with the outcome table, sign-out confirm, sync page rendering. Strings through `data-` attributes on the script tag.
- GOTCHA: one replay loop at a time (a `navigator.locks.request("kh-replay", …)` guard, or an in-memory flag as fallback); do not replay entries of another user; stop at the first network error.
- VALIDATE: e2e journeys.

**B6. Sync page**: `core:sync` route and template; add `/sync/` to the saved pages and prefetch list.

**B7. Translations, docs, PRD.** French for every new string; `docs/operations.md` "Working offline" (what works, what is waiting, limits); `docs/development.md` "Making an action work offline" (add the include, the allowlist entry, the test); PRD note.

---

## Testing Strategy (write first)

### Integration (Django)
| Test | Expected |
|---|---|
| `test_prefetch_header_does_not_consume_messages` | message still there on the next normal GET |
| `test_service_worker_saved_page_rules` | `/sw.js` contains the allowlist, exclusions, `kh-saved`, message stripping, `MAX_PAGES` |
| `test_duplicate_request_runs_once` | POST twice with the same `kh_request_id`: one stock change, second answers duplicate |
| `test_failed_request_can_be_retried` | view raising 500 rolls the id back, retry runs |
| `test_other_user_same_id_is_not_a_duplicate` | uniqueness is per user |
| `test_old_processed_requests_are_cleaned` | rows older than 14 days removed |
| `test_only_allowlisted_forms_are_queueable` | rendered forms for each URL name: queue fields present only for the allowlist |
| `test_sync_page_and_offline_page_have_no_personal_data` | no user name or token in `/offline/` |
| `test_get_pages_in_prefetch_allowlist_have_no_side_effects` | GET twice, database unchanged |

### E2E (Playwright)
1. **Navigate offline**: prefetch, offline, every tab and a stock "Use" page open, `/` shows the household list, banner shows the saved time.
2. **Queue and replay**: offline, use 200 ml of milk -> back on stock with "Waiting to be sent", pending link shows 1; online -> the stock amount drops once, link disappears.
3. **Not twice**: replay a queued request whose first attempt had reached the server (simulate by posting it first with the same id): amount lowered once.
4. **Conflict**: queue "discard", delete that stock item online, replay -> entry `failed` with the server's message, shown on the sync page, other entries still sent.
5. **Shopping save conflict**: queue the grocery save, change the plan, replay -> failed "Your list changed" kept for the user.
6. **Sign out with waiting changes** asks first; confirming empties queue and saved pages.
7. **Sign in as someone else**: the other user's queue is not replayed.

### Edge cases
- [ ] Offline with empty cache -> offline page
- [ ] Storage quota exceeded -> page still served from the network
- [ ] Session expired while offline -> `signin` status, queue kept
- [ ] Two tabs open: replay guarded by the lock
- [ ] Form submitted online but the connection drops mid-request -> queued with the same id, server dedupes
- [ ] No JS: forms behave exactly as before

---

## Validation Commands
```bash
export KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh
./scripts/checks.sh
uv run pytest -m e2e -q
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py makemessages -l fr --no-obsolete --no-location && uv run python manage.py compilemessages
```
EXPECT: all green. Then browser checks at 390/320/768/1280 px, light and dark (pending link, badges, sync page), `accessibility` and `click-path-audit` skills as `CLAUDE.md` requires.

### Manual validation
- [ ] Real phone: airplane mode, move across tabs, use an item, return online, see it applied once.
- [ ] Second phone changes the same item meanwhile, sync reports the conflict.
- [ ] PostgreSQL: the `core` migration applies (new table only).

## Acceptance Criteria
- [ ] Every tab and the pages one tap away open offline after one online visit
- [ ] The listed quick actions work offline, are marked waiting, are sent once in order, and failures are reported
- [ ] Nothing waiting is lost silently (sign-out confirms; failed entries stay until dismissed)
- [ ] No flash message, name or token is ever saved in a page copy
- [ ] Tests first, all checks pass, French complete

## Completion Checklist
- [ ] Replay goes through the normal views (no new rules outside `services.py`)
- [ ] Every new string translated (EN/FR)
- [ ] `docs/` explain the limits honestly
- [ ] Part A usable and committed before Part B starts

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Replay applies an action twice | Medium | High | `kh_request_id` + `ProcessedRequest`, tested with a lost-response simulation |
| Stale saved copy leads to an action on changed data | High | Medium | Server rules still apply; conflicts reported; "Waiting" marks; saved time in the banner |
| Wrong person's queue sent after a user switch | Low | High | `kh_user` matched to `body[data-user]`; sign-out confirm and clear |
| Pre-fetch uses data / battery | Medium | Low | 60 pages max, idle only, 15 minute freshness, honours save-data |
| Replay outcome misclassified (success parsed from HTML) | Medium | Medium | Conservative: anything not clearly a redirect without error/warning stays `failed` and visible; covered by e2e |
| iOS evicts caches/IndexedDB after days of non-use | Medium | Medium | Documented; queue is sent on every app open; pages re-saved on visit |
| Size of change | High | Medium | Two parts; Part A releasable alone |

## Notes
- Chosen over Background Sync because iOS Safari does not support it and the household is phone-first.
- Open follow-ups, not in scope: offline "add stock" (needs the search page and food forms saved), time-of-action stamps on replay, a "last synced" indicator, and offline editing of plan items.
