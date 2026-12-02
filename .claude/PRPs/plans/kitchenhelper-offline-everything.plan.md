# Plan: Everything works offline, except catalogs (Phase 9)

## Summary
Phase 7 and its follow-up made every page readable offline and let the *quick actions* (use, move,
discard, done, tool toggles, saving shopping) be queued. This phase makes the rest of daily use work
offline too: **add stock** (any food, a custom food, a dish), **edit stock lines**, **add, edit and
remove plan items**, **create, edit, copy and delete recipes**, **custom tools**. Things made offline
**show up at once** as "not sent yet" cards and in the pickers, and are sent in order when the
signal returns. Only catalog work (admin curation, catalog import/export) and account or household
management (sign-in, invitations, members) still need a connection.

## User Story
As a household member with no signal, I want to add what I bought, plan meals and write a recipe,
so that I never wait for a connection to keep my kitchen up to date.

## Problem → Solution
Creation and editing pages need the server: adding stock searches the catalog and uses food ids,
new things are not visible anywhere until sent. → Name-based offline forms, a small saved food
list for picking, a local overlay of pending items, and the existing replay queue.

## Decisions taken
- **Food picking (recommendation accepted in this plan): a small working set, never the whole
  catalog.** The phone saves `foods.json` per household: the foods the household uses (stock,
  recipes, plan, history, its own custom foods) plus up to 200 "essentials" (catalog foods used by
  the most households), at most about 600 entries (tens of KB compressed). Picking searches that
  list offline. A food not in it is created as a custom food (name, unit, measured by) and later
  curated into the catalog (Phase 8). Online, the full catalog and any future external provider are
  searched by the server as today; the phone never downloads a catalog.
- **Created offline shows locally at once** (user choice): pending cards in lists and the new names in
  pickers, drawn from the queue. It is an overlay, not a second copy of the data: totals, shortages,
  the grocery list and the plan's coverage are server computations and update when the changes are sent.

## Metadata
- **Complexity**: XL. Four stages, each shippable: **E1** working-set food picker and offline add
  stock; **E2** plan items and stock edits; **E3** recipes; **E4** overlay polish, custom tools, the rest.
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md` (new Phase 9)
- **Depends on**: full offline mode (queue, sync page), Phase 8 for curation of offline-made foods
- **Estimated Files**: about 35

---

## UX Design
### Before
```
Offline: tabs open, quick actions queue. "Add to stock" (search page), "Add to plan", "New recipe",
"Edit" -> offline page.
```
### After
```
Offline > Stock > Add:   [search the saved foods]  Milk  Wheat flour  Tomatoes ...
                         not found? [Add food that is not in the list: name, measured by, unit]
         form (built on the phone from the food's unit): amount, place, expiry  [Save]
         -> "Saved on your phone." Stock list shows at the top:
            "Milk 1 l · Not sent yet"
Plan > Add: recipe or food by name (saved names + names pending); saved, shown "Not sent yet"
Recipes > New: whole recipe form works; the card "Pancakes · Not sent yet" appears in the list
Back online: sent in order; cards turn into normal rows; failures stay on "Changes to send"
```
### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Add stock | search page and id URLs, online | one add form with a saved food picker, works offline | server form stays for no-JS |
| Custom food | online form | works offline (name and unit); usable at once by name | merged into the catalog later by an admin |
| Plan add/edit/remove | online | queued; names resolved on send | `stock_item` dish choice needs the dish to exist |
| Recipes new/edit/copy/delete | online | queued; ingredient names resolved on send | |
| Edit a stock line | online | queued | |
| Pending items | invisible | "Not sent yet" cards, names in pickers | cannot be edited or used until sent |

---

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `core/static/core/sw.js`, `offline-queue.js`, `kh-idb.js`, `core/middleware.py` (`ProcessedRequestMiddleware`) | The queue, replay, ids and sync page this phase extends |
| P0 | `inventory/views.py` (`AddSearchView`, `AddStockView`, `StockEditView`), `inventory/entry_views.py` (`FoodCreateView`, `DishAddView`), `inventory/forms.py` | Add stock, custom food and dish today |
| P0 | `plans/forms.py` (`EntryForm`: `recipe_name`, `food_name`, `quantity`, `stock_item`), `plans/views.py` (`AddView`, `EditView`, `DeleteView`), `plans/services.py` (`EntryInput`, `_resolve_food`) | Plan forms already refer to things **by name**: they work offline once sent by name |
| P0 | `recipes/forms.py`, `recipes/views.py`, `recipes/services.py`, `recipes/templates/recipes/form.html` | Ingredient and tool rows are names; `datalist`s come from `suggestions` |
| P0 | `catalog/models.py` (`Food`, `visible_foods`), `inventory/services.py` (`add_stock`, `_food_parts`), `inventory/defaults.py` | What a food carries (measure, unit, location, shelf life, pack size) |
| P1 | `core/templates/core/_offline_fields.html`, tests `tests/core/test_offline_forms.py`, `tests/e2e/test_offline_queue.py` | How a form opts in; the allowlist test |
| P1 | `docs/design-direction.md`, `docs/development.md` ("Making an action work offline") | UI rules and the queue contract |

## External Documentation
| Topic | Takeaway |
|---|---|
| IndexedDB | Holds the queue, the saved food list and the overlay; usable from page and worker |
| `Intl`, `String.normalize("NFD")` | Accent-insensitive offline search matching the server's `normalize` |
| HTTP caching of JSON | `foods.json` is served `private`, versioned by a hash, saved by the worker like a page |

---

## Design
### 1. The saved food list (E1)
- `GET /h/<id>/foods.json` (member only): `[{id, name_en, name_fr, measure_type, unit, aisle, default_location, default_shelf_life_days, default_pack_size, always_available, custom}]`, ETag by content hash. Built in `catalog/queries.py` (`working_set(household)`): household custom foods, foods of its stock lines, recipe lines (own and catalog recipes it planned), plan items and history, plus `ESSENTIALS = 200` catalog foods ordered by number of households that hold them (ties by name). Capped at 600; stable order.
- The worker saves it with the pages (path allowlist) and `offline-prefetch.js` fetches it. A new `core/static/core/foods.js` searches it offline with the same normalization as `core.i18n.normalize` and returns the same ranking rule as `search_choices` (prefix first).
- `search_choices` online is unchanged; it is where a future external provider plugs in (results are imported as catalog foods when first used, then appear in the working set).

### 2. Add stock offline (E1)
- One page `stock/add/` with a picker and a form built by JS from the food entry (amount for weight/volume/count/portions with unit label, level choice for level foods, place, expiry with the food's default shelf life, pack-size suggestion). Without JS the existing search page and `add/f/<id>/` stay.
- New POST `stock/add/` taking `food` (id) **or** `food_name` (+ `measure_type`, `unit` when creating): reuses `inventory.services.add_stock` and the custom-food creation rule (`FoodCreateView`), so one rule set serves online and offline. Offline the queue sends `food_name` (names are stable; ids of offline-made foods do not exist yet).
- Dishes (`add_dish`) and custom food are the same pattern.

### 3. Names, not ids, for everything made offline (E2 to E4)
- Plan forms already send `recipe_name` and `food_name`; recipes send ingredient and tool names; stock lines created offline are addressed by food name. So things made offline can refer to each other **without temporary ids**: send order preserves dependencies (a food, then the recipe using it, then the plan item).
- Where the server picks by id (`stock_item` dish choice, edit/used/move pages of a line that does not exist yet), the pending item is shown as "Not sent yet" and cannot be chosen or edited until sent.
- Dependent changes whose earlier change failed are marked "depends on a change that could not be applied" (a name that never got created fails to resolve and is reported by the server's own message).

### 4. Local overlay (E1 and E4)
- Each queued creation carries `kh_kind` (`stock`, `plan`, `recipe`, `food`, `tool`) and a short `kh_label` already present. `offline-overlay.js` reads the queue and, on pages that declare `data-overlay="<kind>"` on their list container, inserts "Not sent yet" cards (label, time, link to the sync page). It also adds pending names to the recipe/food/tool `datalist`s and to the stock picker.
- Edits and removals show the existing "Waiting to be sent" mark; a pending removal hides nothing.
- No local arithmetic: coverage, grocery list, shortages and totals refresh after sending.

### 5. Queueable forms
Add to the allowlist (`data-offline-queue` + `_offline_fields.html`, tested by `tests/core/test_offline_forms.py`): stock add (new page), custom food, dish add, stock edit, plan add/edit, recipe create/edit/copy/delete, custom tool add. Stay online-only: sign-in, passwords, language, household create/invite/join/leave/members, admin and catalog import/export, curation.

### 6. Dating
Replays are stamped when sent. This phase adds the time of the action: the form sends `kh_occurred_at` (set at submit), `ProcessedRequestMiddleware` exposes it as `request.kh_occurred_at`, and `inventory.services.log_event` and default expiry computations use it when present and within 14 days (never in the future). This removes the biggest known limit of the queue.

---

## Files to Change (by stage)
| Stage | Files |
|---|---|
| E1 | `catalog/queries.py` (`working_set`), `core/views.py` or `inventory/views.py` (`foods.json`), `core/static/core/foods.js`, `inventory/views.py` + `inventory/urls.py` (unified add POST), `inventory/templates/inventory/add_stock.html` (picker page), `core/static/core/offline-queue.js` (kind in fields), `core/static/core/offline-overlay.js`, `sw.js` (save `foods.json`), `offline-prefetch.js` |
| E2 | `plans/templates/plans/entry_form.html`, `plans/_item.html` (edit/remove forms), `inventory/templates/inventory/form_page.html` (edit), `core/templates/core/_offline_fields.html` (kind), `tests/core/test_offline_forms.py` |
| E3 | `recipes/templates/recipes/form.html`, `detail.html` (copy), confirm for delete, `recipes/views.py` (context for label/next) |
| E4 | overlay containers in `stock.html`, `plan.html`, `recipes/list.html`, `tools.html`; custom tool form; dating (`core/middleware.py`, `inventory/services.py`); `docs/` |
| All | `locale/fr`, tests below, `docs/operations.md`, `docs/development.md`, PRD |

## NOT Building
- A full local copy of the database or offline coverage, grocery and shortage arithmetic.
- Downloading the catalog, or offline use of an external catalog provider.
- Editing or using an item that was made offline before it is sent (it is shown, not actionable).
- Conflict merging between two people editing the same thing offline (the later send is reported).
- Offline sign-in, passwords, household, invitations, members, admin, catalog curation, catalog CSV.
- Background Sync API (iOS lacks it); sending still runs when the app is open.

---

## Step-by-Step Tasks
### E1: saved food list and add stock
1. **Tests first**: `working_set` (household foods, used foods, essentials cap, no other household's custom foods, stable order); `foods.json` member-only with ETag; unified add POST by id and by name (creates a custom food when new, rejects a clash with a catalog name by using the catalog food); offline-forms allowlist; e2e: go offline, add Milk by picker and a custom food, see "Not sent yet" cards, go online, stock lines exist once.
2. **Server**: `working_set`, `foods.json`, `AddStockView` POST by `food`/`food_name`.
3. **Client**: `foods.js` search (accent-insensitive), picker page, field builder from the food entry, overlay cards for `stock`.
4. **Worker/prefetch**: save and refresh `foods.json`.
- **GOTCHA**: names collide: a custom food named like a catalog food must resolve to the visible one (same rule as `_resolve_food` in plans); amounts use `Decimal` strings, never floats; the picker must work without JS by falling back to the server search page.
### E2: plan items and stock edits
5. **Tests**: queueable allowlist for plan add/edit/remove and stock edit; e2e plan a recipe by name offline.
6. **Templates**: add the fields to the forms; `kh_next` is the plan or stock page; names from saved datalists plus pending names.
### E3: recipes
7. **Tests and templates**: the recipe form (rows are JS-built; check it submits as plain fields); copy and delete; e2e: create a custom food and a recipe using it offline, plan it, go online, everything resolves in order.
### E4: overlay polish, tools, dating
8. Overlay containers on list pages; custom tool add; `kh_occurred_at` end to end (middleware, `log_event`, tests: replayed use is dated at the action time, a future or very old value is ignored).
9. Docs, French, PRD, reports.

## Testing Strategy
| Test | Expected |
|---|---|
| Replay order with dependencies (food, recipe, plan item) | all applied once, in order |
| Earlier change refused | dependent change reported with the server message, not lost silently |
| Duplicate send of a creation | applied once (request id) |
| Offline-made name equals an existing name | resolves to the existing item, no duplicate |
| `foods.json` for a household never lists another household's custom foods | yes |
| Overlay cards disappear after the change is sent and the page reloads | yes |
| Dated replay | event time is the action time within 14 days, else the send time |
| No JS | every page still works online with the old forms |
### Edge cases
- [ ] Working set empty (new household): only essentials
- [ ] Two phones create the same custom food offline: second resolves to the first
- [ ] Food made offline, then merged into the catalog by an admin before the queue sends (name resolves to the catalog food)
- [ ] Storage full or IndexedDB blocked: forms fall back to online-only with a clear message
- [ ] Very long recipe (many rows) round-trips through the queue body

## Validation Commands
```bash
export KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh
./scripts/checks.sh && uv run pytest -m e2e -q
```
EXPECT: green. Manual: real phone in airplane mode through the whole journey; browser checks at 390/320/768/1280 px, light and dark; `accessibility` and `click-path-audit`.

## Acceptance Criteria
- [ ] Add stock, plan, recipes and custom foods and tools work offline and show as "Not sent yet"
- [ ] A recipe made offline can be planned offline; everything sends in order, once
- [ ] Only catalog work and account/household management need a connection
- [ ] The phone stores a small food list, not the catalog
- [ ] Tests first, checks pass, French complete, docs list what works offline

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Dependent changes fail because an earlier one was refused | Medium | Medium | Name-based references, ordered replay, explicit "depends on" reporting |
| Working set too small, the food the user wants is missing | Medium | Low | Offer "add food not in the list", curated later; size is a setting |
| Overlay feels like a full local app and hides that totals are stale | Medium | Low | Cards say "Not sent yet"; banner says figures update when sent |
| Large JS surface without a JS test runner | High | Medium | Playwright journeys per stage; keep logic small and in few files |
| Backdated stamps abused | Low | Low | Only within 14 days, never future, ignored otherwise |
| Scope too big for one change | High | Medium | Ship E1 to E4 as separate PRs |

## Notes
- Recommended order of the three new plans: **F4 buy offsets shortages** (small, do first), **Phase 8 catalog curation**, **Phase 9 offline everything** (benefits from curation for the foods made offline).
- The working-set design also keeps the door open to a large external catalog: only what the household uses is ever on the phone.
