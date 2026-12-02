# Plan: Offline lists and server hardening (Phase 7)

## Summary
Make the grocery list and the plan readable, and the grocery ticks usable, in a shop with no
signal, and make the server easier to keep running: a stale-backup check, a custom 500 page,
Docker log rotation and an automated dependency audit. The update guide and off-site backup guide
already exist (`docs/deployment.md` "Updating", `docs/operations.md` "Backups"), so they only get
small additions.

## User Story
As a household member shopping with a poor connection, I want my grocery list to open and my
ticks to survive without signal, so that I can shop and save once I am back online. As the admin
I want the server to tell me when backups stop and to survive disk, 500 and dependency problems
without a terminal session.

## Problem → Solution
`/sw.js` is a do-nothing service worker (install only); offline the app shows the browser error,
and ticks on the list are lost on reload. No check notices a stopped backup; Django's bare 500
page is unstyled and untranslated; Docker logs grow without limit; nothing audits dependencies.
→ A caching service worker with an offline fallback, ticks kept in `localStorage`, plus four small
operational changes.

## Metadata
- **Complexity**: Medium
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 7 "Polish and operations" (offline lists, hardening). **Deferred, not in this plan**: scheduled push of the catalog export to Git and barcode scanning (user chose offline lists + hardening only).
- **Estimated Files**: ~16 (8 source, 6 tests, 2 docs)

---

## UX Design

### Before
```
Shop, no signal ──► "You are not connected" (browser error page), list gone
Ticked 5 items, page reloads or app is reopened ──► ticks lost
```

### After
```
Online:  open Groceries or Plan once ──► copy kept on the phone
Offline: open Groceries ──► last copy + banner "You are offline. Showing the last saved list."
         tick items ──► kept on the phone (survive reload)
         "Add ticked items to stock" disabled, note "Save when you are back online"
Back online: banner goes, ticks restored, button enabled, user taps save as usual
Not cached page offline ──► small "You are offline" page with a link back to the list
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Grocery list offline | browser error | last copy, ticks kept | Read + tick only |
| Plan page offline | browser error | last copy (read only) | Forms on it need the network |
| Save shopping offline | n/a | disabled with a note | No background sync: stale lists must be re-checked by the server (`signature`), so saving stays online-only |
| Sign out | n/a | cached pages and ticks cleared | Shared phones |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `core/views.py` | 1-80 | `SERVICE_WORKER_SCRIPT` and `service_worker` view to replace |
| P0 | `core/static/core/sw-register.js` | all | Registration to extend (messages, online/offline events) |
| P0 | `core/static/core/ui.js` | all | Progressive-enhancement style: IIFE, `data-` attributes, works without JS |
| P0 | `groceries/templates/groceries/list.html`, `_row.html` | all | The form to enhance; checkbox names `buy_f_<pk>`, `buy_t_<tool>`, hidden `lines` = list signature |
| P1 | `groceries/views.py` | 1-100 | POST flow; stale signature → warning + redirect |
| P1 | `core/templates/base.html`, `404.html` | all | Where the offline banner goes; error page shape |
| P1 | `tests/core/test_views.py` | 1-60 | Existing service-worker tests to update |
| P1 | `backups/services.py` | 97-160 | `list_backups`, `run_backup_cycle` |
| P1 | `backups/management/commands/backup_db.py` | all | Command style |
| P2 | `docker-compose.yml`, `.github/workflows/ci.yml` | all | Logging and audit changes |
| P2 | `docs/design-direction.md` | all | Required before touching templates/CSS |

## External Documentation
| Topic | Source | Key Takeaway |
|---|---|---|
| Service worker caching | MDN "Using Service Workers" | `fetch` handler with `event.respondWith`; `navigator.onLine` is unreliable, so detect failure from the failed `fetch` |
| `Cache.put` | MDN | Never cache redirects or non-200 responses; clone before putting |
| Playwright offline | Playwright docs `context.set_offline` | May not reach the service worker's own fetches in every version; see Risks |

---

## Patterns to Mirror

### Progressive enhancement (ui.js)
```js
document.querySelectorAll('[data-tick-all]').forEach(function (button) {
  button.hidden = false;           // hidden until JS runs; page works without it
```
Strings reach JS through `data-*` attributes on the script tag (`data-show`, `data-copied`), so
they stay translated by Django. Add the offline strings the same way.

### Service worker view (core/views.py)
```python
def service_worker(request): 
    response = HttpResponse(SERVICE_WORKER_SCRIPT, content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
```
Keep `no-cache` (browsers must always re-check `sw.js`). Move the script to a static-like file
read at import (`core/static/core/sw.js`) or keep the constant; either way the view still serves it
from `/`.

### Management command (backups)
Subclass `BaseCommand`, `handle(self, *args, **options)`, raise `CommandError` on failure, write
with `self.stdout.write`.

### Tests
`pytestmark`/markers `unit|integration|e2e`; `client: Client` fixture; e2e uses the shared Chromium
from `tests/e2e/conftest.py`. Translations test fails on untranslated strings: run
`makemessages --no-obsolete --no-location`, write French by hand, `compilemessages`.

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `core/static/core/sw.js` | CREATE | The service worker source (cache rules, offline fallback) |
| `core/views.py` | UPDATE | Serve `sw.js` from that file; add `offline` view |
| `core/urls.py` | UPDATE | `offline/` page route |
| `core/templates/core/offline.html` | CREATE | Fallback when an uncached page is requested offline |
| `core/templates/500.html` | CREATE | Standalone, translated server-error page (no `base.html`, no DB) |
| `core/templates/base.html` | UPDATE | Offline banner element, `data-` strings, logout form hook |
| `core/static/core/sw-register.js` | UPDATE | Show/hide the banner, clear caches on logout |
| `core/static/core/ui.js` | UPDATE | Keep ticks in `localStorage`, disable save offline |
| `core/static/core/app.css` | UPDATE | `.offline-banner` using existing tokens |
| `groceries/templates/groceries/list.html` | UPDATE | `data-offline-form` + a note under the save button |
| `backups/management/commands/check_backup.py` | CREATE | Exit non-zero when the newest backup is too old |
| `backups/services.py` | UPDATE | `newest_backup_age(backup_dir, now)` helper |
| `kitchenhelper/settings.py` | UPDATE | `KH_BACKUP_MAX_AGE_HOURS` (default 36) |
| `docker-compose.yml` | UPDATE | Log rotation anchor on all services; `check_backup` as the backup service healthcheck |
| `.github/workflows/ci.yml` | UPDATE | `pip-audit` job |
| `.github/dependabot.yml` | CREATE | Weekly updates for pip (uv), Docker and Actions |
| `.env.example`, `docs/operations.md`, `docs/development.md`, PRD | UPDATE | Document; mark Phase 7 partly complete |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | New strings |
| Tests | see Testing Strategy | |

## NOT Building
- Saving shopping while offline, background sync, or any offline write queue (a stale list must be re-checked by the server).
- Offline use of other pages (stock, recipes), or caching of POST responses.
- Barcode scanning; scheduled push of the catalog export to Git (both deferred in the PRD).
- A new update or off-site backup guide (existing ones stay; only a short offline and backup-check note is added).
- Alerting by email or push when a backup is stale (the healthcheck and `docker compose ps` surface it).

---

## Step-by-Step Tasks

### Task 1: Service worker with caching (tests first)
- **ACTION**: Replace the do-nothing worker with `core/static/core/sw.js`, served by `core.views.service_worker`.
- **IMPLEMENT**:
  - `CACHE = "kh-pages-v1"`, `STATIC = "kh-static-v1"`.
  - `install`: `skipWaiting`, pre-cache `/offline/`. `activate`: delete caches not named above, `clients.claim`.
  - `fetch` (GET only, same origin only):
    - Navigations whose path matches `^/h/[0-9a-f-]{36}/(groceries|plan)/$` (query string ignored for the cache key except `group`): network first; on 200 and not redirected, `cache.put` a clone; on network failure return the cached copy, else `/offline/`.
    - Other navigations: network first; on failure `/offline/`. Never cached.
    - `/static/*`: stale-while-revalidate into `STATIC`.
    - Everything else: untouched (network).
  - `message` event `{type: "clear"}`: delete both caches.
- **MIRROR**: Service worker view pattern. Keep `Cache-Control: no-cache` on `/sw.js`.
- **GOTCHA**: Only cache `response.status === 200 && !response.redirected && response.type === "basic"`. A redirect to the login page must never be stored under a household URL. Do not cache anything but the two page types (account, invite and admin pages hold personal data).
- **VALIDATE**: `pytest tests/core/test_views.py` (see tests below).

### Task 2: Offline fallback page and banner
- **ACTION**: `offline/` view and template (extends `base.html`; text "You are offline", link "Back to the groceries" is not possible without the household id, so link to `core:home`). Banner `<p class="offline-banner" role="status" hidden>` in `base.html`.
- **IMPLEMENT**: `sw-register.js`: on load and on the `online`/`offline` events, show the banner when `!navigator.onLine` (advisory only; the worker's fallback does not depend on it).
- **MIRROR**: `404.html` page shape; `docs/design-direction.md` (one page shape, tokens not raw numbers).
- **GOTCHA**: Banner text goes through `data-offline` on the script tag (translated). Banner must be `hidden` by default so no-JS pages are unchanged.
- **VALIDATE**: `/offline/` returns 200 for an anonymous client; banner `hidden` attribute present in the page.

### Task 3: Keep grocery ticks on the phone
- **ACTION**: In `ui.js`, for `form[data-offline-form]`: key `kh-ticks:<pathname>:<signature>` (the hidden `lines` value, so a changed list starts clean). Save the set of checked `buy_*` checkbox names (and amounts of edited `amount` inputs are NOT saved; ticks only) on every `change`; restore on load; remove the key when the form submits.
- **IMPLEMENT**: When offline, disable the submit button and show the note `<p class="muted" data-offline-note hidden>Save when you are back online. Your ticks are kept.</p>`; re-enable on `online`. Prune keys of other signatures for the same path.
- **GOTCHA**: Wrap every `localStorage` access in try/catch (private windows throw). Never throw into the rest of `ui.js`. The server stays the source of truth: restoring ticks only changes checkboxes, the stale-signature check still runs on POST.
- **VALIDATE**: e2e journey below.

### Task 4: Clear everything on sign out
- **ACTION**: In `sw-register.js`, on submit of `form[action$="/accounts/logout/"]` post `{type: "clear"}` to the worker, delete `localStorage` keys starting `kh-ticks:`.
- **GOTCHA**: Do not block the submit; do the clearing synchronously before it. Check the real logout URL in `accounts/urls.py` and select by `action` accordingly.
- **VALIDATE**: unit test of the script is not practical; cover in e2e (cache empty after sign out).

### Task 5: Custom 500 page
- **ACTION**: `core/templates/500.html`, standalone HTML (inline minimal style via the same static CSS link is allowed but no `url` tags needing DB, no `user`, no `base.html`). Django's default `server_error` renders it with no context.
- **IMPLEMENT**: "Something went wrong on our side. Your data is safe. Try again in a minute." plus a plain link to `/`. `{% load i18n %}`.
- **VALIDATE**: test with `Client(raise_request_exception=False)` against a view patched to raise, `DEBUG=False`: status 500, body contains the translated heading in en and fr.

### Task 6: Stale backup check
- **ACTION**: `newest_backup_age(backup_dir: Path, now: datetime) -> timedelta | None` in `backups/services.py` using `list_backups` and the timestamp in the file name (not mtime, so copies do not reset it). `check_backup` command: exit 0 with the age when newer than `settings.BACKUP_MAX_AGE_HOURS`, `CommandError` when older or none exist.
- **IMPLEMENT**: Setting `BACKUP_MAX_AGE_HOURS = env.integer("KH_BACKUP_MAX_AGE_HOURS", 36)`; compose `backup` service `healthcheck: test: ["CMD","python","manage.py","check_backup"]`, `interval: 1h`, `start_period: 26h` (no backup exists until the first night).
- **MIRROR**: `backup_db` command.
- **GOTCHA**: The `backup` service has `healthcheck.disable: true` today and its environment is deliberately minimal; add the new variable to its `environment:` block. A fresh install has no backup yet: `start_period` covers it.
- **VALIDATE**: command tests below; `docker compose config` parses.

### Task 7: Log rotation, dependency audit
- **ACTION**: In `docker-compose.yml` add `x-logging: &logging {driver: json-file, options: {max-size: "10m", max-file: "3"}}` and `logging: *logging` on `web`, `backup`, `caddy`. In `ci.yml` add a job `audit` (`uv export --no-dev --frozen --no-hashes | uvx pip-audit -r /dev/stdin --disable-pip`) that is allowed to fail the PR; `.github/dependabot.yml` weekly for `pip`, `docker`, `github-actions`.
- **GOTCHA**: `pip-audit` needs the network, so it is a CI job, not part of `./scripts/checks.sh`. Keep ruff-line limit and YAML valid.
- **VALIDATE**: test reads `docker-compose.yml` text and asserts each service has a `logging` key (pattern: `tests/previewctl/test_remote_up_script.py` reads repo files).

### Task 8: Translations, docs, PRD
- **ACTION**: `makemessages`, hand-written French for: offline banner, offline page, save note, 500 page. Add to `docs/operations.md` a "Using the lists offline" paragraph and "Is my backup running?" (`docker compose ps` shows `backup` as unhealthy when the newest backup is older than `KH_BACKUP_MAX_AGE_HOURS`). Add to `docs/development.md` the service-worker rules (what is cached, why saving stays online). PRD: Phase 7 `in-progress`, note deferred items. `.env.example`: `KH_BACKUP_MAX_AGE_HOURS`.
- **VALIDATE**: `pytest tests/core/test_translations.py`.

---

## Testing Strategy (write first)

### Unit / integration
| Test | Input | Expected | Edge? |
|---|---|---|---|
| `test_service_worker_*` | GET `/sw.js` | 200, JS, `no-cache`; body mentions `/offline/`, only the two page patterns, `status === 200` and `redirected` guards | Guard regression |
| `test_offline_page_is_public` | anonymous GET `/offline/` | 200 | |
| `test_500_page_is_translated_and_standalone` | view raises, `DEBUG=False`, en and fr | 500 with matching heading, no `KitchenHelper` nav, no DB access | Yes |
| `test_newest_backup_age_reads_the_file_name` | files with old mtime, new name | age from name | Yes |
| `test_newest_backup_age_none_without_backups` | empty dir | `None` | Yes |
| `test_check_backup_ok / stale / missing` | recent, 40 h old, none | exit 0, `CommandError`, `CommandError` | Yes |
| `test_compose_rotates_logs` | read compose file | every service has `logging` with `max-size` | |
| `test_compose_backup_has_healthcheck` | read compose file | `check_backup` present for `backup` | |

### E2E (Playwright, `tests/e2e/test_offline.py`)
1. Sign in, add a plan item that needs food, open Groceries (online, worker active).
2. `context.set_offline(True)`, reload: list is shown, banner visible, save button disabled.
3. Tick a row, reload offline: still ticked. `set_offline(False)`: banner hidden, button enabled; save succeeds.
4. Sign out: cache for the page is gone (`caches.keys()` has no `kh-pages-v1` entries for the household path).

### Edge Cases Checklist
- [ ] Redirect to login never cached under a household URL
- [ ] List changed meanwhile: ticks keyed by signature, so old ticks are not applied
- [ ] `localStorage` unavailable: page still works
- [ ] Two users on one phone: sign out clears pages and ticks
- [ ] First-ever visit offline: `/offline/` shown
- [ ] No JS: pages behave exactly as before

---

## Validation Commands

```bash
export KH_SECRET_KEY=test KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh
./scripts/checks.sh                       # ruff, mypy, bandit, Django checks, tests, coverage >= 80%
uv run pytest tests/core tests/backups -q
uv run pytest -m e2e tests/e2e/test_offline.py -q --trace off
uv run python manage.py makemessages -l fr --no-obsolete --no-location && uv run python manage.py compilemessages
docker compose config -q                  # only if Docker is available
```
EXPECT: all green. Browser check at 390, 320, 768 and 1280 px in light and dark for the banner and the offline page, then `accessibility` and `click-path-audit` as `CLAUDE.md` requires.

### Manual validation
- [ ] Phone: open the list, switch to airplane mode, reopen the app, tick, return online, save.
- [ ] `docker compose ps` shows `backup` healthy after the first backup.

## Acceptance Criteria
- [ ] Grocery list and plan open offline after one online visit; ticks survive reload
- [ ] Saving is online-only and explained
- [ ] Sign out clears cached pages and ticks
- [ ] Custom 500 page, stale-backup healthcheck, log rotation, CI audit and Dependabot in place
- [ ] Tests first, all checks pass, French complete

## Completion Checklist
- [ ] Follows the progressive-enhancement and command patterns above
- [ ] Every new string translated (EN/FR)
- [ ] No secrets, no new dependencies in the app
- [ ] Docs and PRD updated; deferred items stated

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Authenticated pages served to the wrong person from the phone cache | Low | High | Cache only the two household page types, only 200 non-redirected, clear on sign out |
| A stale worker keeps serving old assets | Medium | Low | Stale-while-revalidate for static, versioned cache names, `no-cache` on `sw.js` |
| Playwright `set_offline` does not stop worker fetches | Medium | Medium | Fall back to `context.route("**/*", abort)` after the first load |
| Healthcheck flaps right after install | Low | Low | `start_period` 26 h |
| Offline banner relies on `navigator.onLine` (can say online on a dead connection) | Medium | Low | The worker's fallback still serves the cache; banner is advisory |
| `pip-audit` flags a transitive issue and blocks PRs | Medium | Low | Job not required; fix or pin on the next Dependabot PR |

## Notes
- Done list and tick restore are deliberately limited: amounts and storage edits made offline are not kept, only ticks, to avoid restoring an out-of-date edit onto a changed list.
- PostgreSQL is untouched: no migrations in this phase.
- Open question left for later: whether the stale-backup status should also appear in the admin site.
