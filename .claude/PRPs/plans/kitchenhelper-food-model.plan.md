# Plan: One "food" type, recipes with outputs, buying and cooking food (Phase 6, part B)

## Summary
Ingredients, household custom ingredients and prepared dishes become **one type, `Food`**. Every recipe takes food lines and **produces a food**. The plan can **buy food** and **cook food using food in stock or planned cooked food**. This replaces the earlier Part B plan ("makes amount on a recipe"): the output is now part of the model, not an add-on. Delivered as three pull requests, each shippable and green on its own: **F1** the food model and migration, **F2** recipe outputs, **F3** buy food and planned cooked food.

## User Story
As a household cook, I want everything I eat, buy, keep or cook to be the same kind of thing, so that a cooked rice batch, a lasagne and a bag of flour can all be in stock, planned, bought and used by recipes without special cases.

## Problem -> Solution
Three parallel concepts (catalog `Ingredient`, household `CustomIngredient`, prepared dish stock lines with a free-text name) with their own forms and rules; recipes have no output; cooked things cannot feed other recipes -> one `Food` model (catalog or household-owned, any measure including portions), one stock line type, recipes with an output food, plan items for cook, meal prep, buy and eat.

## Decisions
User decisions (2026-12-02):
- D1: **one type "food"**, merging ingredients, cooked things and prepared dishes. Update all code and the database. "Food" is the word in the app everywhere (French: "aliment").
- D2: **all recipes take food and produce food.** Catalog recipes must use **catalog foods** for lines and output; custom recipes may also use the household's custom foods.
- D3: **"Buy food"** is a plan item for **any food** and an amount, replacing the ready-meal-only "Bought meal".
- D4: you can plan to cook food **using food in stock or planned cooked food** (planned output counts as future stock).

Design decisions made to carry those out (flag any you disagree with):
- D5: `Food` lives in the `catalog` app and is the renamed `Ingredient` (table `catalog_food`, ids kept), with a nullable `household` (null = catalog), the same pattern as `Recipe`. `inventory.CustomIngredient` and `inventory.KnownDish` disappear.
- D6: household foods have **one name** (stored in `name_en`, `name_for` falls back like `Recipe`); catalog foods keep both names, enforced by a conditional check constraint. `key` is unique among catalog foods only (null for household foods).
- D7: a new measure type **`portions`** (unit `portion`) for cooked dishes, behaving like a count (decimals allowed as today, shown "2 portions"). Foods can be weight, volume, count, portions or level.
- D8: `StockItem` has one `food` FK (not null). `kind`, `ingredient`, `custom_ingredient`, `name` go. `source_recipe` stays (provenance, "from Pancakes"). `StockEvent.food` replaces `StockEvent.ingredient`; `item_name` stays as the fallback snapshot.
- D9: `RecipeIngredient.food` replaces `ingredient` + `custom_ingredient`. `Recipe.output_food` (required) and `Recipe.output_amount` (> 0, in the food's unit, for the recipe's stated servings, scaled like lines); a level food cannot be an output.
- D10: **default output**: a recipe form pre-fills "makes a new food named like the recipe, in portions, amount = servings"; the author can pick any visible food instead (rice: 600 g). Creating a recipe creates that household food when the default is kept.
- D11: planned output feeds the balance for **meal prep** items (they exist to keep food); a plain **cook** is eaten now, so its output defaults to 0 stored and does not count as future stock. Both store whatever the cook confirms. Documented on the plan page.
- D12: catalog files stay readable: `ingredients.csv` is read as foods (an optional `foods.csv` name is also accepted and preferred; optional `aisle`); `recipes.csv` gains optional `output_food_key` and `output_amount`; a catalog recipe without them gets a catalog food created from the recipe (key = recipe key, portions, amount = servings) so old files still load.
- D13: name lookup for recipe lines resolves catalog foods first, then the household's own (existing behaviour kept); a household food with the same name as a catalog food is allowed.
- D14: **no compatibility aliases** (`Ingredient`, `CustomIngredient`, `StockKind`) are kept: all code and tests are updated.
- D15: because this migrates real data, the rollout note is: **take a backup before deploying F1** (the nightly backup exists; run it on demand first) and keep the previous image until the migration is verified.

## Metadata
- **Complexity**: XL (about 90 files touched, tests included; 3 PRs; 3 migration sets with data migrations)
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 6 Smart suggestions, part B (replaces the "makes amount" plan; Part A is PR #32)
- **Depends on**: PR #32 merged (it touches `plans/coverage.py` and `suggestions/`)

## UX Design
### Before
```
Add to stock: [catalog ingredient] [something not in the list] [a dish]
Recipes: "Ingredients" (catalog or custom) - no output
Plan: Cook, Meal prep, Eat from stock, Bought meal
```
### After
```
Stock: one list of food (flour 800 g, Cooked rice 600 g, Lasagne 2 portions)
Add food: search any food, or create one ("not in the list": name, how measured, aisle)
Recipe: Food lines + "Makes: Lasagne, 4 portions" (default) or "Cooked rice, 600 g"
Plan: Cook, Meal prep, Buy food (any food, amount), Eat food from stock
Plan item shows: "Cooked rice: from your plan (Rice batch)"
```
### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Add to stock | 3 entry paths | "Add food" + "Create food" | dish entry = a food in portions |
| Recipe form | ingredients | food lines and an output | output defaults to a food named like the recipe |
| Plan add | Bought meal (name, portions) | Buy food (food, amount) | grocery list shows it |
| Cook form | portions to keep | "Makes" row (food, amount, place, expiry) | pre-filled |
| Wording | ingredient, dish, prepared meal | food, portions | EN and FR (aliment) |

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `catalog/models.py`, `catalog/csv_io.py`, `catalog/services.py`, `catalog/seeding.py`, `catalog/admin.py` | the model to rename and extend |
| P0 | `inventory/models.py` (StockItem constraints, StockEvent, CustomIngredient, KnownDish), `inventory/services.py`, `consume.py`, `removal.py`, `queries.py`, `forms.py`, `views.py`, `entry_views.py` | every stock rule |
| P0 | `recipes/models.py`, `services.py`, `forms.py`, `queries.py`, `csv_io.py`, `seeding.py` | lines and outputs |
| P0 | `plans/models.py`, `coverage.py`, `cooking.py`, `cook_forms.py`, `services.py`, `forms.py` | plan kinds, balance, cooking |
| P1 | `groceries/queries.py`, `services.py`, `forms.py`, `suggestions/queries.py` | consumers of foods |
| P1 | `tests/conftest.py` (ingredient fixtures), `tests/groceries/helpers.py` | fixture seams to rename once |
| P2 | `docs/development.md`, `starter-catalog/README.md`, `.claude/PRPs/prds/kitchenhelper.prd.md` (quantity model) | docs to update |

## Patterns to Mirror
- Catalog-or-household rows with a nullable `household`: `recipes.models.Recipe` (names, `name_for`, `is_catalog`, `visible()` query).
- Expand, backfill, contract migrations in one release: add nullable columns, copy data, then make them required and drop the old (Django `RunPython` with `apps.get_model`, idempotent, batched). Mirror `inventory/migrations/0006_backfill_event_ingredient.py` for the backfill style.
- Services start with `check_access`, atomic, keyword-only; views thin; field names from identity, never position.
- Migration tests with Django's `MigrationExecutor` (migrate to the old state, create rows, migrate forward, assert).
- i18n pipeline helpers; every new string in English and French.

## Files to Change (by stage)
| Stage | Area |
|---|---|
| F1 | `catalog` (model, CSV, services, seeding, admin, migrations), `inventory` (models, all services/queries/forms/views/templates, admin, migrations), `recipes` (lines, services, forms, templates, CSV, seeding, migrations), `plans` (coverage, cooking, forms, templates), `groceries`, `suggestions`, `core` wording, locale, docs, about 70 test files |
| F2 | `recipes` (output fields, form, CSV/seeding, catalog output foods), `plans/cooking.py` + cook form, starter catalog (output food rows, README), tests |
| F3 | `plans` (BUY kind, balance with planned output, item view, forms), `groceries` (buy items listed and recorded), `suggestions`, tests, e2e |

## NOT Building
- No unit conversion between foods or between portions and grams (an output amount is in its own food's unit).
- No nutrition, barcode, brand or price data on foods.
- No merging of a household food into the catalog (Phase 8 does that).
- No compatibility aliases for the old names; no dual-write period.
- No recipe workbook import/export (still a follow-up).
- No per-entry choice of which lot to use (still expiry order).

## Stage F1: the food model (PR 1)
Behaviour stays the same except wording and one list; the point is the unified data.

#### Task F1.1: Migration tests first
- **ACTION**: `tests/migrations/test_food_merge.py` using `MigrationExecutor`: build the **old** schema state with a catalog ingredient, a custom ingredient, three stock lines (ingredient, custom, dish "Lasagne" twice with different case and household), stock events, a recipe line using each kind, a known dish, plan entries; migrate forward; assert: catalog food ids unchanged; each custom ingredient became a household food with its measure, place, shelf life, aisle; dishes became one household portions food per (household, lowercase name) and both lines point at it; events keep `item_name` and point to the food; recipe lines point to the right food; `KnownDish` rows became foods or were already covered; nothing lost, counts equal; re-running is safe; two households with the same custom name stay separate.
- **VALIDATE**: fails first (no migration yet).

#### Task F1.2: Schema, expand
- **ACTION**: `catalog` 0003 renames `Ingredient` to `Food`, adds `household` (nullable FK, `related_name="foods"`), makes `key` nullable, replaces the unique key and non-blank name constraints with the conditional ones (D6), adds measure type `portions`. `inventory`/`recipes` expand migrations add nullable `food` FKs (`StockItem`, `StockEvent`, `RecipeIngredient`) next to the old columns.
- **GOTCHA**: `RenameModel` renames the table and repoints FKs in other apps; run `makemigrations --check` after. SQLite needs the table rebuild (Django does it); PostgreSQL renames in place. Keep `related_name`s unique.

#### Task F1.3: Backfill
- **ACTION**: one `RunPython`, batched and idempotent, per the test in F1.1: ingredient FKs copy to `food` (same id); custom ingredients create household foods (name in `name_en`, measure and defaults copied, `aisle` copied) and map ids in memory; dish names create one household portions food per (household, lower(name)) with a default place `fridge`; events, recipe lines and stock lines get `food`; known dishes without a stock line become foods too (so quick re-entry keeps working).
- **VALIDATE**: F1.1 passes; run it twice.

#### Task F1.4: Contract
- **ACTION**: make `food` non-null on `StockItem` and `RecipeIngredient`, drop `kind`, `ingredient`, `custom_ingredient`, `name` from `StockItem`, `ingredient`/`custom_ingredient` from `RecipeIngredient` and `StockEvent.ingredient`, drop `CustomIngredient` and `KnownDish`; new constraints: `stock_amount_xor_level` and non-negative stay; `recipe_line_food` replaces the one-ingredient check.
- **GOTCHA**: update the constraint names referenced in tests; check `inventory/admin.py` and `recipes/admin.py` registrations.

#### Task F1.5: Code, module by module (each step keeps `./scripts/checks.sh` green)
- **ACTION**, in this order, running the module's tests after each:
  1. `catalog`: `Food` model methods (`display_name`, `name_for`, `is_catalog`), CSV (`foods.csv` or `ingredients.csv`), services, seeding, admin, `Aisle`.
  2. `inventory`: `StockItem.food`; `StockKind` removed (a dish is a food whose measure is `portions`); `add_stock` takes a food; `add_dish`/`add_prepared` become `add_stock` of a portions food (created on first use by name); `create_custom_ingredient` becomes `create_food(household, ...)` (limits and duplicate-name rules kept: 500 foods, unique name per household); queries, forms, views, templates (search covers all visible foods).
  3. `recipes`: lines resolve to `Food` (catalog first, then own; catalog recipes may only use catalog foods, validated in seeding and services); forms, templates, detail.
  4. `plans`, `groceries`, `suggestions`: `food` everywhere; `stock_key` becomes `food:<id>`; the balance and shortages keep their logic.
  5. `core`/templates wording to "food" (EN and FR).
- **MIRROR**: `Recipe` for the catalog-or-household helpers (`foods_for_household`, `visible_foods(household)`).
- **GOTCHA**: `inventory` must not import `recipes` at import time; the cook path still imports lazily. Remove dead code (`StockKind`, `PORTION_UNIT` special cases) rather than keeping branches.

#### Task F1.6: Tests and fixtures
- **ACTION**: rename fixtures once in `tests/conftest.py` (`flour`, `milk`... stay as names, now `Food`); mechanical rename in tests (`Ingredient` -> `Food`, `ingredient=` -> `food=`, custom ingredient helpers -> `create_food`); keep the behaviour assertions; add tests for household food rules (unique per household, other households' foods invisible, limits).
- **VALIDATE**: `./scripts/checks.sh`, `uv run pytest -m e2e`.

#### Task F1.7: i18n, docs, review, ship
- i18n (Food/Aliment, portions), `docs/development.md` (new "Food" section replacing ingredient notes), `starter-catalog/README.md`, PRD decisions log and quantity model, report; reviewers `django-reviewer` (migrations first), `database-reviewer`, `a11y-architect`; **backup note in the PR description**.

## Stage F2: recipes produce food (PR 2)
#### Task F2.1: Fields and backfill (tests first)
- `Recipe.output_food` (FK `PROTECT`, required after backfill), `output_amount` (`DecimalField(10,3)`, > 0 constraint). Backfill: every recipe gets an output: catalog recipes a **catalog** food (key = recipe key, names from the recipe, portions, aisle other) and household recipes a **household** food named like the recipe (portions); amount = servings.
- Tests: backfill per recipe kind, constraint, level food refused as output, `PROTECT` stops deleting a food that a recipe makes, copying a recipe copies the output (a new household food if the original was a catalog one).

#### Task F2.2: Recipe service, form, page
- Output section pre-filled with "new food named like the recipe, portions, servings" (D10); can pick any visible food and an amount; catalog recipes may only use catalog foods; creating a recipe with the default creates the household food (unique name handling: add a number if taken). Detail page: "Makes 4 portions of Lasagne". Field errors follow the existing pattern.

#### Task F2.3: Catalog files
- `recipes.csv` optional `output_food_key`, `output_amount` (both or neither; the key must be a catalog food; level and always-available refused); missing -> food created from the recipe (D12). Starter catalog: add output foods for the 12 recipes (portions) and `cooked_rice` as the output of a "Cooked rice" recipe (4 servings, 600 g); update the README. Old files still load (test).

#### Task F2.4: Cooking stores the output
- `cook_suggestion` gains `output` (food, amount scaled to the portions cooked, place, expiry from `keeps_days` else the food's shelf life); plain cook pre-fills 0, meal prep pre-fills the full amount (D11); the existing "portions to keep, split between places" rows become output rows of that food; `cook_entry` stores through `add_stock` (records `accepted_default`), keeps `source_recipe`; history shows "Added" with the translated food name; all or nothing.
- Tests: scaled output, edited amount, split between places, 0 stores nothing, level output impossible, meal prep default, decimal comma in French, history entry, atomicity.

## Stage F3: buy food and planned cooked food (PR 3)
#### Task F3.1: Buy food (tests first)
- `Kind.BUY` replaces `BOUGHT`: `PlanEntry.food` FK + `quantity` (amount in the food's unit; for portions foods the portions); migration converts `BOUGHT` entries (title -> a household portions food, servings -> quantity). The add form: search any food, amount with its unit. The grocery list shows buy items in a "To buy" line "planned" and the checklist records them (stock line of that food, entry done); the old "Ready meals" section is removed (they are foods now). Eat-from-stock stays for foods in stock (`kind=stock`).
- Tests: add, edit, remove, listed on the grocery list, recorded through the checklist (all or nothing, stale protection unchanged), converted old entries, French labels.

#### Task F3.2: Planned cooked food in the balance
- `balance(items, stock, outputs)` (design from the earlier plan): meal prep outputs form a future pool per food; an item never uses its own output; stock first, then planned output; shortages on what remains; `Coverage.from_plan` lines; the grocery list shrinks accordingly.
- Tests: need covered by another item's output (either plan order), partly covered, own output excluded, two consumers share one output, done items produce nothing, a fixed query count, the grocery list.

#### Task F3.3: Show it, suggest with it
- Plan item: "Cooked rice: from your plan (Rice batch)"; Use soon ideas count planned output; e2e: plan a rice batch and a rice bowl, the bowl is not short, cook the batch, stock shows Cooked rice, cook the bowl. Layout test covers the new add form at 320 px in French.
- Docs, PRD Phase 6 complete, report, archive this plan.

## Testing Strategy
| Test | Expected |
|---|---|
| migration (old state -> forward) | no row lost, ids kept, custom and dish foods created, events and lines linked |
| household isolation | another household's foods never listed, searched, or usable |
| unique names | per household, case-insensitive; catalog key unique |
| catalog recipe rules | lines and output must be catalog foods |
| recipe default output | household food named like the recipe, portions |
| cook with output | stock of the output food, editable, atomic |
| buy food | listed, recorded, stock added, entry done |
| planned output | covers another item's need; own output excluded |
| wording | EN and FR, no "ingredient" / "dish" left in screens |

### Edge Cases Checklist
- [ ] Two custom ingredients with the same name in different households; a dish named like a catalog food
- [ ] A dish and a custom ingredient with the same name in one household (merge or suffix, decided in the migration and tested)
- [ ] A recipe deleted while planned; a food deleted while in use (PROTECT)
- [ ] 2,000 stock lines and 500 household foods limits kept
- [ ] PostgreSQL and SQLite both migrate (CI runs SQLite; add a PostgreSQL migration run before release)
- [ ] Concurrent cooks and shopping keep the lock order (plan entry, household, then stock lines)

## Validation Commands
```bash
export KH_SECRET_KEY=checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kitchenhelper-checks-data
uv run python manage.py makemigrations --check --dry-run
./scripts/checks.sh
uv run pytest -m e2e -q
```
Also before F1 ships: run the migrations on a copy of the preview database (`backups` module restore into a scratch directory) and compare row counts.

## Acceptance Criteria
- [ ] F1: one Food model; every screen says food; stock, recipes, plan, grocery list and suggestions work on it; migration verified on a copy of real data
- [ ] F2: every recipe has an output food; catalog recipes use catalog foods only; cooking stores the output
- [ ] F3: buy food from the plan; planned meal prep output covers other recipes' needs and the grocery list
- [ ] No leftover `Ingredient`, `CustomIngredient`, `StockKind`, `KnownDish` in code or tests; French complete; 320 px clean; ruff, mypy, bandit clean; coverage at least 80%

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Data migration loses or mislinks rows | Medium | Households lose stock history | Tests on old-state fixtures, idempotent backfill, count checks, backup before deploy, rehearsal on a copy |
| Very large diff hides regressions | High | Bugs ship | One module at a time with tests green after each; three PRs; reviewers on migrations first |
| Catalog repository (external) lacks new columns | Medium | Seeding errors | All new columns optional; old files create outputs automatically |
| Name clashes when merging dishes and custom foods | Medium | Duplicate or merged foods | Defined rule (suffix on clash), tested |
| PR #32 and F1 conflict | Medium | Rework | Merge #32 first; F1 starts from main |
| Portion foods blur the quantity model | Low | Odd amounts | `portions` behaves exactly like today's dish portions; no conversions |

## Notes
- This supersedes the Part B section of `kitchenhelper-smart-suggestions.plan.md` (outputs on recipes, planned output in the balance); that plan's Part A is done (PR #32).
- An earlier sentence in the PRD says there is "no link between recipes": still true. A recipe links to foods (inputs and an output), never to another recipe.
- Estimated effort: F1 is the heavy one (migration plus a repository-wide rename); F2 and F3 are ordinary feature work on the new model.
