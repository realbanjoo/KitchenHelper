# Plan: One-page grocery checklist, grouping (aisle or recipe) and an optional "why" when throwing away

## Summary
Three requests. The newest: the grocery list and the "Record shopping" review page merge into **one compact, editable checklist page** (no read view followed by a buy view). The other two:

Two small requests from the user. (1) The "Throw away" page no longer forces a reason: the reason stays pre-filled and can be left empty. (2) The grocery list can be shown grouped by aisle (items sorted by name inside each aisle, the default) or grouped by the recipe each line is for. This needs a new `aisle` on ingredients (catalog, CSV, custom ingredients).

## User Story
As a household cook, I want to throw something away without explaining myself, and to read my grocery list in shop-walk order or per recipe, so that shopping and bookkeeping take fewer taps.

## Decisions (user answers and defaults)
- D1 (user): the reason on "Throw away" is **optional** (keep the page and the pre-filled reason, allow empty). Waste figures still use the reason when present; history shows no reason when empty.
- D2: group choices are two: **Aisle** (default) and **Recipe**. Within an aisle, items are sorted by name (accent-insensitive, `core.i18n.normalize`).
- D3: aisles are a fixed list, in walk order: produce, bakery, meat_fish, dairy_eggs, pantry (dry goods, tins, spices), drinks, frozen, other. Stored as `Ingredient.aisle` (TextChoices, default `other`).
- D4: the CSV column `aisle` is optional (like `always_available`); starter catalog gets it filled for all 117 ingredients. Seeding never overwrites an existing ingredient (`update_existing=False`), so it **fills `aisle` only where it is still `other`**; otherwise existing deployments would keep everything in "Other".
- D5: custom ingredients get an `aisle` field too (picker in the custom ingredient form, default Other).
- D6: the chosen grouping is passed as `?group=aisle|recipe` and remembered in the session (`grocery_group`), so coming back from the review page keeps it.
- D7 (revised by D9): recipe grouping: one section per plan item (title), in plan order. Because every ingredient is now an editable row with unique field names, an ingredient needed by several items appears **once**, under the first item that needs it, with a muted "also for Bread" hint (its `needed_for`). Items with nothing left to buy get no section. "Running out", "Ready meals" and tools keep their own sections.
- D8 (superseded by D9): there is no separate review page any more.
- D9 (user, new): **one page**. `groceries:list` renders the list as a form; every line is an editable row; one filled button **"Add ticked items to stock"** (POST to the same URL). The `shop/` URL stays as a permanent redirect to the list so old links keep working; `ShopView`, `shop.html` and "I went shopping" go away.
- D10: **rows start unticked** (a checklist you tick as you go; the old review page pre-ticked everything). A **"Tick all"** button (small enhancement in `core/static/core/ui.js`, hidden without JS) ticks every row. Only ticked rows count; unticked rows are never applied, even if edited. **To confirm with the user** (the earlier decision was pre-ticked).
- D11: **compact row**: one line = checkbox + name (+ muted `for Crepes`) + amount input with its unit on the right (level items show an "out" badge instead of an amount). Under it a native `<details>` whose `<summary>` shows the defaults as text ("Pantry · expires 1 Dec 2027"); opening it shows the place select and the expiry date. No JavaScript needed, defaults visible, everything editable on the spot. Ready meals: portions input on the main line, same details. Tools: checkbox row only ("I own it now").
- D12: stale-list protection stays (`lines` signature hidden field, `StaleListError`). When the list changed or a field is invalid the page re-renders bound to the POST, keeping ticks and edits, with the failing rows' details opened. `record_shopping` and its rules do not change.

## Metadata
- **Complexity**: Medium
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: N/A (follow-up to Phase 5)
- **Estimated Files**: about 20 (2 migrations)

---

## UX Design

### Before
```
Groceries
[I went shopping]
To buy        Milk 500 ml for Crepes
              Flour 200 g  for Bread, Crepes
Running out   Salt out
Ready meals / Tools
```
### After
```
Groceries            Group by: (Aisle) (Recipe)   [Tick all]
Produce
 [ ] Carrot · for Soup                 [ 3 ] item
     ▸ Fridge · expires 8 Dec
Dairy & eggs
 [x] Milk · for Crepes                 [ 500 ] ml
     ▸ Fridge · expires 8 Dec
Pantry
 [ ] Flour · for Bread, Crepes         [ 1000 ] g
     ▾ Where [Pantry v]  Expires [2027-12-01]      <- details open
Running out:  [ ] Salt  out
Ready meals:  [ ] Pizza               [ 2 ] portions
Tools:        [ ] Pan — I own it now
[ Add ticked items to stock ]          (the one filled button)
```
One page: the list and the checklist are the same screen. Recipe view = same rows, one section per recipe.
Recipe view: `Crepes` card: Milk 500 ml, Flour 100 g, Tool: Pan; `Bread` card: Flour 100 g; then Running out, Ready meals.

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Throw away | Reason required | Reason optional, pre-filled | Select gets an empty choice "No reason" |
| Grocery list | One flat "To buy" list | Chips Aisle / Recipe, grouped sections | Chips are links with `aria-current`, 44 px high |
| Custom ingredient form | No aisle | "Aisle" select, default Other | |
| Review page | Separate page after "I went shopping" | Gone: the list is the form; compact rows, defaults in a `<details>`, one button | `shop/` redirects to the list |

---

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `inventory/removal.py:155-175`, `inventory/forms.py:142-144`, `inventory/views.py:366-405` | discard flow, `DiscardReason`, event `reason` is already `blank=True` (`inventory/models.py:186`) |
| P0 | `groceries/queries.py` (all), `groceries/templates/groceries/list.html`, `groceries/views.py` | grouping lives in a query helper; template renders sections |
| P0 | `catalog/models.py:22-60`, `catalog/csv_io.py:20-70,175-300`, `catalog/services.py:20-95`, `catalog/seeding.py:60-110`, `catalog/admin.py` | new ingredient field end to end |
| P1 | `inventory/models.py:41-75`, `inventory/forms.py:156-170`, `inventory/services.py` (`create_custom_ingredient`) | custom ingredient aisle |
| P1 | `groceries/forms.py` (`ingredient_lines`, `to_buy_rows`, `running_out_rows`) | review order |
| P1 | `starter-catalog/ingredients.csv`, `starter-catalog/README.md`, `docs/development.md` | data and docs |
| P2 | `tests/groceries/*`, `tests/inventory/test_removal*`, `tests/catalog/*csv*`, `tests/core/test_translations.py` | test patterns |

## Patterns to Mirror
- Optional CSV column: `always_available` in `catalog/csv_io.py` (`_REQUIRED_INGREDIENT_COLUMNS = INGREDIENT_COLUMNS[:-1]`). Put `aisle` last-but-one and keep both optional: required = columns before `aisle`.
- Business rules in `services.py`; views thin; `HouseholdMemberRequiredMixin`; services start with `check_access`.
- Session preference: use `request.session`, read in the view only, pass the value into the query helper (pure function of its arguments).
- Every user string translated (EN/FR) with the scratchpad i18n helpers; never put a constant inside `_()`.
- Tests first; annotate all signatures; files under 800 lines.

## Files to Change
| File | Action | Justification |
|---|---|---|
| `catalog/models.py` | UPDATE | `Aisle` TextChoices + `Ingredient.aisle` |
| `catalog/migrations/0002_ingredient_aisle.py` | CREATE | adds the column, default `other` |
| `catalog/csv_io.py`, `catalog/services.py`, `catalog/seeding.py` | UPDATE | optional `aisle` column in import/export, fill-if-other rule on seeding |
| `catalog/admin.py` | UPDATE | show/filter aisle |
| `starter-catalog/ingredients.csv`, `starter-catalog/README.md` | UPDATE | aisle for all ingredients; document column and the fill rule |
| `inventory/models.py` + `inventory/migrations/0005_customingredient_aisle.py` | UPDATE/CREATE | `CustomIngredient.aisle` (reuse `catalog.models.Aisle`) |
| `inventory/forms.py`, `inventory/services.py`, `inventory/templates` (custom form if it lists fields by hand) | UPDATE | aisle picker, saved on create |
| `inventory/forms.py`, `inventory/removal.py`, `inventory/views.py` | UPDATE | optional reason on discard |
| `groceries/queries.py` | UPDATE | `aisle` on `GroceryLine`, `by_aisle()` / `by_recipe()` |
| `groceries/views.py`, `groceries/templates/groceries/list.html` | UPDATE | chips, grouped sections, session memory |
| `groceries/forms.py` | UPDATE | `ShoppingForm` drives the list page: rows built per group, unticked by default, compact fields |
| `groceries/templates/groceries/list.html`, `_row.html` (renamed from `_shop_row.html`), `shop.html` (DELETE) | UPDATE/DELETE | one-page checklist |
| `groceries/urls.py`, `groceries/views.py` | UPDATE | `shop/` redirects to the list; the list view handles POST |
| `core/static/core/ui.js` | UPDATE | "Tick all" (progressive enhancement) |
| `tests/groceries/test_shop_views.py` | UPDATE/RENAME | becomes `test_checklist_views.py`, posts to the list URL |
| `core/static/core/app.css` | UPDATE | `.chips` / `.chip` reuse if present; group headings |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | strings (aisle names, chips, "No reason") |
| `tests/...` | CREATE/UPDATE | see Testing Strategy; e2e: groceries journey |
| `docs/development.md`, `README.md` | UPDATE | document |

## NOT Building
- No per-store or user-defined aisles, no drag-to-reorder.
- No stored/manual grocery items, no check-off state in the list (shopping is still recorded on the review page).
- No separate review page, no change to how the list is computed or to `record_shopping`'s rules.
- No live-updating button label or running count (needs JS beyond "Tick all").
- No removal of the Throw away reason from history or waste measurement.
- No auto-classification of existing custom ingredients (they start in Other).

---

## Step-by-Step Tasks

### Task 1: Optional reason when throwing away (test first)
- **ACTION**: tests then code. `DiscardForm.reason` becomes `required=False` with an extra first choice `("", _("No reason"))`; the GET initial stays expired/spoiled. `discard_stock(reason: str = "")` accepts `""` (still rejects an unknown value). `log_event(reason="")` already allowed.
- **TESTS**: posting with empty reason discards the line and logs `DISCARDED` with `reason == ""`; unknown reason still 4xx/form error; history row shows no " · " prefix for an empty reason; French "Sans raison".
- **GOTCHA**: the form select is the only place "Why?" appears; check `intro` text still fits ("It is recorded so you can see what goes to waste." stays true: the line is recorded either way).
- **VALIDATE**: `uv run pytest tests/inventory -q`.

### Task 2: `Aisle` choices and `Ingredient.aisle`
- **ACTION**: in `catalog/models.py` add `class Aisle(models.TextChoices)` in the D3 order with translated labels, and `aisle = CharField(max_length=12, choices=Aisle.choices, default=Aisle.OTHER)`. Migration `0002`. Add a helper `AISLE_ORDER` (tuple of values) used for sorting.
- **TESTS**: default is `other`; choices order equals walk order; migration applies on an existing row.
- **GOTCHA**: keep the field out of any place that treats ingredient fields as the unit contract (`clean()` unit checks).

### Task 3: Catalog CSV, services, seeding, admin
- **ACTION**: add `aisle` to `INGREDIENT_COLUMNS` after `always_available`, optional in files; `IngredientRow.aisle` default `other`; invalid value → `RowError(line, "aisle", ...)` listing allowed values; `_ingredient_fields` and `ingredient_to_row` carry it (export round-trips). In `apply_ingredients`, add parameter `fill_blank_aisle` (seeding passes True): for an existing ingredient not updated, set `aisle` only if it is `other` and the file's is not. Seeding calls it; the admin import keeps `update_existing` semantics.
- **TESTS**: file without the column still imports (aisle other); bad value reported with line number; export then import round trip; seeding twice does not overwrite a non-other aisle but fills an `other` one.
- **GOTCHA**: CSV injection guard (`_DANGEROUS_PREFIXES`) applies to every text cell already; no change.

### Task 4: Starter catalog data
- **ACTION**: fill `aisle` for the 117 starter ingredients (produce: vegetables, fruit, fresh herbs; bakery: baguette, bread, tortilla, puff/shortcrust pastry; meat_fish: chicken..shrimp, tofu; dairy_eggs: milk(s), butter, creams, yogurt, cheeses, eggs; pantry: flour, sugar, salt, spices, oils, sauces, rice/pasta, canned, nuts, coffee/tea, baking; frozen: frozen_*; drinks: none today; other: water, cooked_rice, cooked_pasta). Update README table.
- **TESTS**: a test loads `starter-catalog/ingredients.csv` through `parse_ingredients` and asserts no errors and that no row is `other` except water, cooked_rice, cooked_pasta.

### Task 5: Custom ingredient aisle
- **ACTION**: `CustomIngredient.aisle` (same choices, default other, migration `inventory/0005`); `CustomIngredientForm.aisle` ChoiceField; `create_custom_ingredient(..., aisle=Aisle.OTHER)`; view passes it. Where a custom ingredient is created inline by the recipe form (if any), leave default.
- **TESTS**: created with chosen aisle; default other; form renders the picker with translated labels.

### Task 6: Grouping in `groceries/queries.py` (pure, tested first)
- **ACTION**: `GroceryLine.aisle: str` (from `item.aisle`; `needed_for` is already in plan order). Add dataclasses `AisleGroup(aisle, label, lines)` and `RecipeGroup(title, lines, tools)`; functions `by_aisle(grocery) -> tuple[AisleGroup, ...]` (aisle order from `AISLE_ORDER`, lines sorted by `normalize(label)`, empty aisles omitted; level "Running out" lines stay in their own section) and `by_recipe(grocery) -> tuple[RecipeGroup, ...]` (plan order; each ingredient line goes under the **first** item in its `needed_for`, never twice (D7); required tools likewise under the first item needing them; items with nothing to buy are omitted).
- **TESTS**: aisle order and name sort (accents: "Épinards" sorts with "E"); one line per ingredient in the aisle view; recipe view puts a shared ingredient once, under the first recipe, and the line still carries its `needed_for` for the "also for" hint; tools under their recipe; no recipe section when nothing is short; `signature` unchanged (grouping must not change what the form is built from).
- **GOTCHA**: `needed_for` order and `signature` must stay stable; do not let grouping touch `signature` or `record_shopping`.

### Task 7: One-page checklist (view, form, template), test first
- **ACTION**: `GroceriesView` gets `post` (the old `ShopView.post` logic: signature check, `StaleListError` -> warning + fresh list, invalid -> re-render the bound form, other `DomainError` -> non-field error, success -> messages + redirect to the list). `get` builds an unbound `ShoppingForm`, every row unticked. Read `?group=` (aisle, recipe), keep it in `request.session["grocery_group"]`, default aisle. `ShopView` becomes a permanent redirect to the list (keeps `group`). Rename `_shop_row.html` to `_row.html` and rebuild it per D11. Chips (D6) and a "Tick all" button above the sections; one filled button "Add ticked items to stock", no Cancel.
- **IMPLEMENT**: `ShoppingForm` gains `group`; `aisle_groups` / `recipe_groups` return rows grouped like `queries.by_aisle` / `by_recipe` (rows, not lines); the flat `to_buy_rows`, `running_out_rows`, `meal_rows`, `tool_rows` stay. Field names are unchanged (identity-based), so the signature, `to_input` and `record_shopping` are untouched. `clean()` validates only ticked rows.
- **MIRROR**: current `ShopView.post`, `ShoppingForm.clean`, `.chips/.chip` CSS (`app.css:278`), `.crumb`/page shape rules in `docs/design-direction.md`.
- **GOTCHA**: the `<summary>` text is built server-side from the suggestion (localized place and date) and uses the posted values when bound. No field may appear twice on the page (D7). At 320 px: amount input at most 7rem wide, summary wraps; check French. The `<details>` of a row with an error gets `open`. Keep a `fieldset` with a visually hidden legend per row; error links in the summary keep working because ids are unchanged. Enter in an amount submits the whole form: with nothing ticked it shows "Tick what you bought.", which is right.
- **TESTS** (rewrite `test_shop_views.py` as `test_checklist_views.py`, posting to the list URL): GET shows rows unticked, defaults in summaries, no amount for level lines, chips and "Tick all"; only ticked rows are recorded; edits (amount, place, expiry) apply; unticked but edited rows are ignored; nothing ticked -> "Tick what you bought."; stale list -> warning, nothing applied; double submit applies once; French decimal comma; forged fields ignored; non-member 404; `shop/` redirects (keeps `group`); group preference persists; no duplicate field names in recipe view; error re-render keeps ticks, opens the failing row's details, summary links work; fixed query count.
- **VALIDATE**: `uv run pytest tests/groceries -q`.

### Task 8: Remove the old review page leftovers
- **ACTION**: delete `shop.html`, the "I went shopping" button and the `groceries:shop` reverse in `list.html`; update `tests/e2e/test_groceries.py` (plan -> Groceries -> tick -> change a place in the details -> "Add ticked items to stock" -> stock shows it, list empty) and `tests/e2e/test_layout.py` (drop `shop`, add `groceries` with `?group=recipe`); update `docs/development.md` and `docs/design-direction.md` where they describe the review page.

### Task 9: French, docs, e2e
- **ACTION**: i18n pipeline (`makemessages` → `missing.py` → `new_fr.py` → `addfr.py` → `fill_po.py` → `compilemessages`): aisle names (Fruits et légumes, Boulangerie, Viandes et poissons, Produits laitiers et œufs, Épicerie, Boissons, Surgelés, Autre), "Group by"/"Grouper par", "Aisle"/"Rayon", "Recipe"/"Recette", "No reason"/"Sans raison". Update `docs/development.md` (Groceries and Catalog sections), `starter-catalog/README.md`, README status. Extend `tests/e2e/test_groceries.py`: tick a row, open its details, change the place, save; switch to Recipe and back; "Tick all" works; chips and rows fit at 320 px in French (no sideways scroll, nothing clipped).
- **VALIDATE**: `./scripts/checks.sh`, `uv run pytest -m e2e`.

### Task 10: Review and finish
- Run `django-reviewer`, `python-reviewer`, `a11y-architect` on the diff; fix findings; write the report in `.claude/PRPs/reports/`; archive this plan to `plans/completed/`.

---

## Testing Strategy
| Test | Input | Expected | Edge |
|---|---|---|---|
| discard without reason | POST reason="" | line deleted, event reason "" | yes |
| discard with forged reason | reason="x" | form error | yes |
| csv without aisle column | old file | imports, aisle other | yes |
| csv bad aisle | `aisle=aile3` | RowError with line | yes |
| seeding fills other | existing row aisle other, file `dairy_eggs` | becomes dairy_eggs | yes |
| seeding keeps chosen | existing `pantry`, file `dairy_eggs` | stays pantry | yes |
| group by aisle | 3 aisles | walk order, name sorted, accents ok | |
| group by recipe | two items share flour | flour once, under the first, "also for" the second | yes |
| group preference | `?group=recipe` then none | recipe remembered | |
| unticked edit | row edited but not ticked | not applied | yes |
| shop redirect | GET `shop/?group=recipe` | 301 to the list with group | |
| error re-render | bad amount on a ticked row | row details open, error linked | yes |
| signature | any grouping | identical | yes |
| translations | all new strings | test_translations passes | |

### Edge Cases Checklist
- [ ] Ingredient with unknown/blank aisle in old data (migration default) lands in Other
- [ ] Empty list in both groupings
- [ ] Plan item with no shortage does not create an empty recipe card
- [ ] Running out lines never appear inside aisles (no duplicates)
- [ ] Custom ingredient from another household never leaks (already household scoped)
- [ ] Non-member gets 404 on both views

## Validation Commands
```bash
export KH_SECRET_KEY=checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kitchenhelper-checks-data
uv run python manage.py makemigrations --check --dry-run
./scripts/checks.sh
uv run pytest -m e2e -q
```
EXPECT: no pending migrations, all checks green, coverage at least 80%.

## Acceptance Criteria
- [ ] Throw away works with an empty reason; history stays readable
- [ ] Grocery list defaults to aisle grouping, switchable to recipe grouping, choice remembered
- [ ] Starter catalog has an aisle for every ingredient; existing deployments get aisles on next seeding
- [ ] Custom ingredients can be given an aisle
- [ ] The list is the only grocery page: compact rows, editable on the spot, nothing needs a second page; recording shopping behaves exactly as before (same service, same messages)
- [ ] French complete; 320 px layout clean in both languages; ruff, mypy, bandit clean

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Existing DB keeps every ingredient in Other | High if unhandled | Aisle view useless | Seeding fill-if-other rule (D4) + test |
| An ingredient under several recipes would duplicate form fields | High if unhandled | Wrong data posted | D7: one editable row plus an "also for" hint; test no duplicate field names |
| Unticked by default surprises someone used to pre-ticked | Medium | Forgotten items | "Tick all" button; confirm with the user |
| Grouping leaks into `signature` and breaks stale protection | Low | Review form always stale | Grouping is read-only presentation; test signature equality |
| Custom/third-party catalog repo lacks the column | Medium | Import error | Column optional |

## Notes
- Throw-away reason: the user asked not to be forced to explain; waste measurement keeps working because the pre-filled reason is still saved unless the user clears it.
- Not decided here: whether "Used up" should become a one-tap button; offered earlier, the user chose "optional reason" instead.
