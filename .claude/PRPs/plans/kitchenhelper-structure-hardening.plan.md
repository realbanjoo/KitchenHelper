# Plan: Structure and correctness hardening

## Summary
An architecture review (read-only, file:line verified; items 1 and 2 re-checked by hand) found no oversized files but four real structural problems: offline replay treats every redirect as success, food names are matched three different ways, app layers are inverted with import cycles, and base code and test helpers are duplicated. This plan fixes them in dependency order. No backward compatibility is needed (no prod yet), so schema changes and migration squashing are allowed.

## User Story
As the maintainer, I want one rule for each concern (replay outcome, food identity, layering), so that changes stay small, tests stay cheap and offline replay never loses or flips a change.

## Problem → Solution
Replay ids are consumed by refused changes, names collide on accents, `catalog` ↔ `inventory` cycle → explicit outcome flag, a stored normalized name key, a layer order enforced by a test.

## Metadata
- **Complexity**: XL (split into 5 phases; each phase is one PR)
- **Source PRD**: N/A (maintenance)
- **Estimated Files**: ~120 touched, mostly moves

---

## Phases (do in order)

### Phase A — Test factories and shared base view (S–M, do first)
- **A1 Factories (finding 9)**: create `tests/factories.py` with one `stock()`, one recipe builder, one `household_food`. Replace the copies in `tests/catalog/test_curation.py:36,56`, `tests/groceries/helpers.py:16,40`, `tests/inventory/test_services_use.py:23`, `tests/plans/test_coverage.py:118,139`, `tests/recipes/test_services.py:374`, `tests/catalog/test_models.py:107`, `tests/inventory/test_models.py:24`; drop the duplicate `household` fixture at `tests/households/test_services.py:40`.
- **A2 `HouseholdPageView` (finding 5)**: one base in `households/` holding the `page`/`url`/`fail` helpers now duplicated in `inventory/views.py:44-63` (403), `plans/views.py:31-46` and `recipes/views.py:29-39` (404). One error mapping: 404 (as `docs/development.md:52` says). Replace the inline checks at `plans/views.py:127-130`, `recipes/views.py:187-189`, `groceries/views.py:81-82`, `plans/cook_views.py:93-94`.
- **VALIDATE**: `./scripts/checks.sh`; no behaviour change except 403→404 in inventory (update those tests first).

### Phase B — Replay outcome contract (M, user-visible correctness)
- **Evidence**: `core/middleware.py:115` keeps the request id for any 3xx, but refusals also redirect (`recipes/views.py:92-93,122-123`, `plans/views.py:222-223`, `plans/cook_views.py:52-54,70-75`, `groceries/views.py:66-70,78-80`, `inventory/tool_views.py:52-54`). A refused change burns its id, breaking the rule that refusals may be re-sent. `offline-queue.js:146-164` guesses the result by scanning HTML. `ToolToggleView` (`inventory/tool_views.py:47-51`) flips the current state, so a late replay can do the opposite. `sw.js:185` falls back to a non-UUID id that the middleware ignores (`core/middleware.py:85-89`).
- **Tasks (tests first)**:
  1. Tests in `tests/core/test_processed_requests.py`: a refused POST (redirect + failure flag) does not consume its id; an accepted one does.
  2. Failure flag on the request (`request.kh_failed`) set by the `HouseholdPageView.fail` path (from A2) and by every refusal above; middleware rolls back when set; response gets `X-KH-Outcome: done|refused`.
  3. `offline-queue.js` reads that header instead of HTML classes.
  4. Tool form posts the wanted state (`owned=1|0`); view sets it instead of flipping.
  5. One UUID helper in `kh-idb.js`, used by `sw.js:185`.
  6. Extend `tests/e2e/test_offline_queue.py` with a refused-then-retried journey.
- **GOTCHA**: bump the service worker cache version (`PAGES`) when static files change.

### Phase C — One food-name identity (M)
- **Evidence**: DB rule is `Lower(name_en)` (`catalog/models.py:122-126`); `iexact` checks at `inventory/services.py:188-194,220,225,342` are accent-sensitive; Python-side scans at `inventory/services.py:356-369`, `recipes/services.py:109-126`, `catalog/curation_views.py:123-127`; JS copy `foods.js:18-19` vs `core/i18n.py:8-12`. "Creme" and "Crème" can coexist.
- **Tasks**: add stored indexed `Food.name_key` (normalized via `core.i18n`), unique per household (and for catalog foods); fill it in `save`; replace the scans with one `catalog/lookup.py`; shared fixture of name cases that both a Python test and a JS test (e2e or node) must pass; migration (edit `catalog/0001` after Phase F, or add `0008` now and squash later).
- **VALIDATE**: new test: creating "Crème" when "Creme" exists is refused.

### Phase D — Layering (L, moves only)
- **Order**: core → accounts → households → catalog → inventory/recipes → plans → groceries/suggestions → curation.
- **Tasks**: (1) new `curation` app takes `catalog/curation*.py` and `curation_views.py` (breaks the `catalog`↔`inventory` cycle at `catalog/curation.py:21-24`, `inventory/review_views.py:10`); (2) move `_new_food`, `create_food`, `food_by_name`, `dish_food` (`inventory/services.py:188-369`) to `catalog/foods.py`; (3) callers use `households.services.require_member_or_admin` instead of `inventory.services.check_access` (`plans/services.py:21`, `plans/cooking.py:32`, `recipes/services.py:23`); (4) display helpers `inventory/defaults.py:32-75` → `catalog/display.py`; one translated `LOCATION_CHOICES` and level choices in `catalog.measures` (three copies today); (5) remove the in-method import at `inventory/views.py:74-75`; (6) extend `tests/test_runtime_imports.py` to enforce the layer order.
- **GOTCHA**: move tests with the code; keep each commit green.

### Phase E — Size and strictness (M)
- Split `recipes/services.py` (534: `validation.py`, `copying.py`), `recipes/csv_io.py` (504), `inventory/views.py` (492: move `FoodsJsonView`, `AddSearchView`, `AddStockView` to `entry_views.py`), `catalog/curation.py` (485: preview/merge/promote).
- mypy strict globally (`pyproject.toml:85-102` exempts core, households views, accounts, catalog parts); keep narrow exceptions for admin only; update `docs/development.md:208`. Reduce the 128 `Any` uses (23 in `inventory/views.py`).
- Offline route registry (finding 7): one `core/offline.py` producing a routes file for `sw.js` (`:13-18,54-56,177`) and `offline-prefetch.js:5,9-13`; test it in `tests/core/test_offline_forms.py`.

### Phase F — Cleanup (S–L, last)
- Move `households/confirm.html` and `form_page.html` kind handling to `core/templates/core/` (finding 11).
- Settings: `kitchenhelper/settings.py:96` data-dir side effect; `env.integer(..., min, max)` for the range checks at `:132-137`.
- Tools as household-owned rows like foods (finding 10, L, optional; needs a decision).
- Squash migrations to one `0001` per app and delete `tests/migrations/` (32 migrations today). Only after C and tool unification.

## NOT Building
- No new features; no behaviour change beyond 403→404, refused-replay semantics, accent-insensitive names.
- No PostgreSQL migration work beyond running the new migrations once on it.

## Validation Commands
```bash
KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh ./scripts/checks.sh
```
EXPECT: ruff, mypy, bandit, Django checks, tests ≥ 80% coverage all pass; e2e passes after B and E.

## Acceptance Criteria
- [ ] A refused offline change can be sent again; an accepted one never runs twice
- [ ] "Creme" / "Crème" cannot coexist; Python and JS agree on the shared cases
- [ ] Layer test enforces the order, no cycles
- [ ] No source file over 800 lines, none of the four listed over 400
- [ ] mypy strict on all but admin

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Large moves break imports/translations | M | M | One phase per PR, `makemessages` rerun, green at every commit |
| Service worker serves stale JS | M | M | Bump cache version in B and E |
| Migration squash loses data in previews | L | L | Previews are disposable; do last |

## Notes
Reviewer's suggested order: factories → replay + base view → names → layering → splits → strict → routes → tools → templates → squash.
