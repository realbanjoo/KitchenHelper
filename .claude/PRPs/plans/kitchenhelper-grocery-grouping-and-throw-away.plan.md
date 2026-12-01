# Plan: Grocery grouping (aisle or recipe) and an optional "why" when throwing away

## Summary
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
- D7: recipe grouping: one section per plan item (title) with its ingredient shortages (that item's own share, not the merged total) and its missing tools; then "Running out" and "Ready meals" as today. An ingredient needed by two items appears under both.
- D8: the review page ("Record shopping") rows are ordered by aisle then name (walk order); it has no grouping switch.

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
Groceries                       Group by: (Aisle) (Recipe)   <- two chips, links
[I went shopping]
Produce        Carrot 3 · for Soup
Dairy & eggs   Milk 500 ml · for Crepes
Pantry         Flour 200 g · for Bread, Crepes
Running out    Salt · out
Ready meals / Tools            (recipe view: tools sit under their recipe)
```
Recipe view: `Crepes` card: Milk 500 ml, Flour 100 g, Tool: Pan; `Bread` card: Flour 100 g; then Running out, Ready meals.

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Throw away | Reason required | Reason optional, pre-filled | Select gets an empty choice "No reason" |
| Grocery list | One flat "To buy" list | Chips Aisle / Recipe, grouped sections | Chips are links with `aria-current`, 44 px high |
| Custom ingredient form | No aisle | "Aisle" select, default Other | |
| Review page | Order of the list | Aisle then name | |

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
| `groceries/queries.py` | UPDATE | `aisle` on `GroceryLine`, per-entry shares, `grouped_by_aisle()` / `grouped_by_recipe()` |
| `groceries/views.py`, `groceries/templates/groceries/list.html` | UPDATE | chips, grouped sections, session memory |
| `groceries/forms.py` | UPDATE | review rows ordered by aisle then name |
| `core/static/core/app.css` | UPDATE | `.chips` / `.chip` reuse if present; group headings |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | strings (aisle names, chips, "No reason") |
| `tests/...` | CREATE/UPDATE | see Testing Strategy; e2e: groceries journey |
| `docs/development.md`, `README.md` | UPDATE | document |

## NOT Building
- No per-store or user-defined aisles, no drag-to-reorder.
- No stored/manual grocery items, no check-off state in the list (shopping is still recorded on the review page).
- No grouping switch on the review page; no change to how the list is computed.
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
- **ACTION**: `GroceryLine.aisle: str`; `_Merged` also keeps `by_entry: dict[str, Decimal | None]` (title → that item's own shortage) and `GroceryLine.shares: tuple[tuple[str, str], ...]` (title, formatted amount). Add dataclasses `AisleGroup(aisle, label, lines)` and `RecipeGroup(title, lines, tools)`; functions `by_aisle(grocery) -> tuple[AisleGroup, ...]` (aisle order from `AISLE_ORDER`, lines sorted by `normalize(label)`, empty aisles omitted; level "Running out" lines stay in their own section, not in aisles) and `by_recipe(grocery) -> tuple[RecipeGroup, ...]` (plan order, then nothing else: running out and meals are separate sections).
- **TESTS**: aisle order and name sort (accents: "Épinards" sorts with "E"); merged shortage keeps one line per ingredient in aisle view; recipe view shows each item's own share and the two shares add to the merged total; tools under their recipe; `signature` unchanged (grouping must not change what the review form is built from).
- **GOTCHA**: `needed_for` order and `signature` must stay stable; do not let grouping touch `signature` or `record_shopping`.

### Task 7: View and template
- **ACTION**: `GroceriesView` reads `?group=` (allowed: aisle, recipe), stores a valid value in `request.session["grocery_group"]`, falls back to the session value, then to `aisle`. Template: chips row (`<nav aria-label="Group by">`, links, `aria-current="true"` on the active one), then sections from `by_aisle` or `by_recipe`. Keep one filled button ("I went shopping"). Section headings are `h2`, aisle names `h3` inside a "To buy" `h2`.
- **TESTS**: default aisle; `?group=recipe` renders recipe cards and persists to the next request; invalid value ignored; empty state unchanged; fixed query count (assert max queries) in both views; 320 px layout via e2e.
- **GOTCHA**: `core/_crumb`/page-shape rules in `docs/design-direction.md`: chips are secondary controls, not a second filled button.

### Task 8: Review page order
- **ACTION**: `ShoppingForm.to_buy_rows` and `running_out_rows` order ingredients by `AISLE_ORDER` then `normalize(label)`; show the aisle name as a small muted line in each row only if cheap, otherwise skip.
- **TESTS**: rows come in aisle order; field names unchanged (identity based), signature unchanged; existing shop tests stay green.

### Task 9: French, docs, e2e
- **ACTION**: i18n pipeline (`makemessages` → `missing.py` → `new_fr.py` → `addfr.py` → `fill_po.py` → `compilemessages`): aisle names (Fruits et légumes, Boulangerie, Viandes et poissons, Produits laitiers et œufs, Épicerie, Boissons, Surgelés, Autre), "Group by"/"Grouper par", "Aisle"/"Rayon", "Recipe"/"Recette", "No reason"/"Sans raison". Update `docs/development.md` (Groceries and Catalog sections), `starter-catalog/README.md`, README status. Extend `tests/e2e/test_groceries.py`: switch to Recipe, assert the recipe title heading, switch back; check the chips fit at 320 px in French (`TABS_THAT_OVERFLOW`-style check on `.chip`).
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
| group by recipe | two items share flour | flour under both, shares add up | yes |
| group preference | `?group=recipe` then none | recipe remembered | |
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
- [ ] Review page follows aisle order; recording shopping behaves exactly as before
- [ ] French complete; 320 px layout clean in both languages; ruff, mypy, bandit clean

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Existing DB keeps every ingredient in Other | High if unhandled | Aisle view useless | Seeding fill-if-other rule (D4) + test |
| Recipe view double counts | Medium | Confusing totals | Show per-item shares; test shares sum to the merged total |
| Grouping leaks into `signature` and breaks stale protection | Low | Review form always stale | Grouping is read-only presentation; test signature equality |
| Custom/third-party catalog repo lacks the column | Medium | Import error | Column optional |

## Notes
- Throw-away reason: the user asked not to be forced to explain; waste measurement keeps working because the pre-filled reason is still saved unless the user clears it.
- Not decided here: whether "Used up" should become a one-tap button; offered earlier, the user chose "optional reason" instead.
