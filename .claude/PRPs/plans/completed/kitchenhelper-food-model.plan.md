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
- D12 (user, 2026-12-02): **no backward compatibility for now, and the catalog must be complete.** The catalog files change format and are all updated here: `foods.csv` replaces `ingredients.csv` (columns as today plus required `aisle`), `recipes.csv` gains required `output_food_key` and `output_amount`, `recipe_ingredients.csv` uses `food_key`. Old-format files are rejected with a clear error, not read. "Complete" means the starter catalog is internally consistent and validated by a test: every recipe line and every recipe output refers to a catalog food, every food has both names, an aisle, a place and a shelf life where sensible, every recipe has an output, and every food used or produced exists. The 12 recipes get their output foods; the catalog is extended with any food a recipe needs.
- D13: name lookup for recipe lines resolves catalog foods first, then the household's own (existing behaviour kept); a household food with the same name as a catalog food is allowed.
- D12b (user, 2026-12-02): **the real catalog lives in a separate private repository** (`KH_CATALOG_GITHUB_REPO`, optional `KH_CATALOG_GITHUB_PATH` and `KH_CATALOG_GITHUB_REF`). `starter-catalog/` in this repository is only the **reference copy and the bundled fallback** (previews without a token use it). So the complete catalog is delivered twice: in `starter-catalog/` here (tested by the build) and in the catalog repository (a pull request there, built from the same files). Seeding never mixes old and new files: the app stops with the clear error from D12 until the catalog repository carries the new format.
- D14: **no compatibility anywhere**: no aliases (`Ingredient`, `CustomIngredient`, `StockKind`), no old-format catalog files, no dual-write, **no data migration of existing households' data** (D15).
- D15: with no compatibility, **existing stock, recipes' custom lines, history and plans on already deployed instances (previews) are discarded** by the F1 migration (it empties the tables that cannot be converted, then reshapes them), and the catalog is re-seeded from the new files. Catalog foods keep their ids where the key matches; household data does not survive. Rollout: take a backup first anyway (the nightly backup exists, run it on demand), tell the friends before deploying, and say so in the PR description. **Confirm this with the requester when F1 is opened.**

## Metadata
- **Complexity**: XL (about 90 files touched, tests included; 3 PRs; schema migrations only, no data conversion)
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
- Plain schema migrations with explicit, logged `RunPython` deletes where data cannot be converted (D15); `catalog/migrations/0002_ingredient_aisle.py` is the style for adding a column.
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
- No compatibility: no aliases, no old-format catalog files, no conversion of existing household data.
- No recipe workbook import/export (still a follow-up).
- No per-entry choice of which lot to use (still expiry order).

## Stage F1: the food model (PR 1)
Behaviour stays the same except wording and one list; the point is the unified data.

#### Task F1.1: Schema tests first
- **ACTION**: `tests/catalog/test_food_model.py` and `tests/inventory/test_models.py`: a catalog food needs both names and a unique key; a household food needs one name, no key, and a unique lowercase name per household (the same name in two households is fine); `portions` is a measure with unit `portion`; a stock line has one `food`; amount xor level and non-negative amounts still hold; a recipe line has one `food`.
- **VALIDATE**: fails first.

#### Task F1.2: Migrations (no data conversion, D15)
- **ACTION**: `catalog` 0003 renames `Ingredient` to `Food` (table `catalog_food`), adds `household` (nullable FK, `related_name="foods"`), makes `key` nullable, swaps the key and name constraints for the conditional ones (D6), adds measure type `portions`. `inventory` migration: deletes stock lines, stock events and known dishes (tables that cannot be converted), then drops `kind`, `ingredient`, `custom_ingredient`, `name` from `StockItem`, adds `StockItem.food` (not null), replaces `StockEvent.ingredient` by `food`, drops `CustomIngredient` and `KnownDish`. `recipes` migration: deletes household recipe lines that point at custom ingredients, replaces the two line FKs with `food`. `plans`: deletes plan entries that point at removed stock lines (bought and eat-from-stock entries) and keeps recipe entries.
- **GOTCHA**: `RenameModel` repoints FKs in other apps; run `makemigrations --check`. SQLite rebuilds the table, PostgreSQL renames in place. The delete steps are explicit `RunPython` operations with a comment saying why, and a log line with the counts. Keep `related_name`s unique.
- **VALIDATE**: `uv run python manage.py migrate` on a scratch database that already holds old-schema data succeeds and leaves the catalog foods in place.

#### Task F1.3: Catalog files and seeding
- **ACTION**: the new formats (D12): `foods.csv`, `recipes.csv` with outputs, `recipe_ingredients.csv` with `food_key`; seeding reads only these (an old file gives an error naming the missing column); `seed_catalog` loads foods first, then tools, then recipes; the admin import/export follow.
- **TESTS**: old-format files are rejected with a clear message; new files round-trip; every error case reports its line and field.

#### Task F1.4b: Update the catalog repository (outside this repo)
- **ACTION**: read the current files of the catalog repository (through `add_repo` once the requester gives its name, read access first), convert **its** content to the new format (it may hold more foods and recipes than the starter, so the conversion is scripted: `ingredients.csv` -> `foods.csv` with `aisle` assigned, `recipe_ingredients.csv` keys renamed, an output food and amount per recipe, then the same completeness checks as the build test run against that folder), commit on a **branch** `food-model` and open a pull request there. Do not merge it before the app is ready.
- **Rollout order**: (1) deploy a preview of F1 with `KH_CATALOG_GITHUB_REF=food-model` and check the seed report is clean; (2) merge the catalog pull request; (3) deploy F1 to the real instance with the ref empty again. Until step 2 the default branch still has old files, so a deploy of F1 without the ref would stop seeding (by design, D12).
- **GOTCHA**: a script `scripts/check_catalog.py` (also used by the build test on `starter-catalog/`) takes a folder path and prints every completeness problem, so the same check can be run on the catalog repository's checkout without the app running.
- **If the repository cannot be attached** (no access), produce the converted files as a folder the requester copies into the repository, plus the check output.

#### Task F1.4: Complete starter catalog
- **ACTION**: rewrite `starter-catalog/` to the new format: `foods.csv` (the 117 ingredients, aisles already set), plus every food the recipes need that is missing, plus one output food per recipe (portions) and the cooked staples (`cooked_rice`, `cooked_pasta`) with recipes that make them; `recipes.csv` outputs; `recipe_ingredients.csv` keys renamed; README rewritten.
- **TESTS** (`tests/catalog/test_starter_catalog.py`): the whole folder seeds with no error; every recipe line food and every recipe output food is a catalog food; no recipe without an output; every food has both names, a valid aisle, place and measure; every food that is not an output or always-available is used by at least one recipe or is a plain pantry item (reported, not failed); keys unique; French names have no leftover English placeholders (a short allow-list for words that are the same in both).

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
#### Task F2.1: Fields (tests first)
- `Recipe.output_food` (FK `PROTECT`, required) and `output_amount` (`DecimalField(10,3)`, > 0 constraint); no backfill (D12, D15: existing recipes are re-seeded or recreated). Migration deletes household recipes that have no output (they cannot be converted) and adds the columns.
- Tests: constraint, level food refused as output, `PROTECT` stops deleting a food that a recipe makes, copying a recipe copies the output (a new household food if the original output was a catalog food), a catalog recipe with a household food as output or line is refused.

#### Task F2.2: Recipe service, form, page
- Output section pre-filled with "new food named like the recipe, portions, servings" (D10); can pick any visible food and an amount; catalog recipes may only use catalog foods; creating a recipe with the default creates the household food (unique name handling: add a number if taken). Detail page: "Makes 4 portions of Lasagne". Field errors follow the existing pattern.

#### Task F2.3: Catalog files
- Outputs are already in the new catalog files (F1.3, F1.4): this task adds the validation in `recipes.seeding` (output food must be a catalog food, level and always-available refused, amount > 0, a recipe whose line or output food is missing is skipped with a row error naming it) and checks the complete catalog test still passes with the real recipe rules.

#### Task F2.4: Cooking stores the output
- `cook_suggestion` gains `output` (food, amount scaled to the portions cooked, place, expiry from `keeps_days` else the food's shelf life); plain cook pre-fills 0, meal prep pre-fills the full amount (D11); the existing "portions to keep, split between places" rows become output rows of that food; `cook_entry` stores through `add_stock` (records `accepted_default`), keeps `source_recipe`; history shows "Added" with the translated food name; all or nothing.
- Tests: scaled output, edited amount, split between places, 0 stores nothing, level output impossible, meal prep default, decimal comma in French, history entry, atomicity.

## Stage F3: buy food and planned cooked food (PR 3)
#### Task F3.1: Buy food (tests first)
- `Kind.BUY` replaces `BOUGHT`: `PlanEntry.food` FK + `quantity` (amount in the food's unit; for portions foods the portions); the migration deletes existing `BOUGHT` entries (D15). The add form: search any food, amount with its unit. The grocery list shows buy items in a "To buy" line "planned" and the checklist records them (stock line of that food, entry done); the old "Ready meals" section is removed (they are foods now). Eat-from-stock stays for foods in stock (`kind=stock`).
- Tests: add, edit, remove, listed on the grocery list, recorded through the checklist (all or nothing, stale protection unchanged), French labels.

#### Task F3.2: Planned cooked food in the balance
- `balance(items, stock, outputs)` (design from the earlier plan): meal prep outputs form a future pool per food; an item never uses its own output; stock first, then planned output; shortages on what remains; `Coverage.from_plan` lines; the grocery list shrinks accordingly.
- Tests: need covered by another item's output (either plan order), partly covered, own output excluded, two consumers share one output, done items produce nothing, a fixed query count, the grocery list.

#### Task F3.3: Show it, suggest with it
- Plan item: "Cooked rice: from your plan (Rice batch)"; Use soon ideas count planned output; e2e: plan a rice batch and a rice bowl, the bowl is not short, cook the batch, stock shows Cooked rice, cook the bowl. Layout test covers the new add form at 320 px in French.
- Docs, PRD Phase 6 complete, report, archive this plan.

## Testing Strategy
| Test | Expected |
|---|---|
| schema and migrations | household tables reshaped, catalog foods kept, constraints hold |
| complete catalog | every recipe line and output is a catalog food; both names; aisles |
| household isolation | another household's foods never listed, searched, or usable |
| unique names | per household, case-insensitive; catalog key unique |
| catalog recipe rules | lines and output must be catalog foods |
| recipe default output | household food named like the recipe, portions |
| cook with output | stock of the output food, editable, atomic |
| buy food | listed, recorded, stock added, entry done |
| planned output | covers another item's need; own output excluded |
| wording | EN and FR, no "ingredient" / "dish" left in screens |

### Edge Cases Checklist
- [ ] The same food name in two households; a household food named like a catalog food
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
Also before F1 ships: run the migrations on a copy of the preview database (`backups` module restore into a scratch directory) and check that the catalog survives and the household tables are empty as intended.

## Acceptance Criteria
- [x] F1: one Food model; every screen says food; stock, recipes, plan, grocery list and suggestions work on it; the new complete catalog seeds cleanly; migration run on a copy of the preview database
- [x] F2: every recipe has an output food; catalog recipes use catalog foods only; cooking stores the output; the starter catalog stays complete
- [x] F3: buy food from the plan; planned meal prep output covers other recipes' needs and the grocery list
- [ ] No leftover `Ingredient`, `CustomIngredient`, `StockKind`, `KnownDish` in code or tests; French complete; 320 px clean; ruff, mypy, bandit clean; coverage at least 80%

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Existing household data on deployed instances is discarded (D15) | Certain | Friends lose stock, history and plans | Requester accepted no compatibility; confirm at F1; backup first; announce before deploying |
| Very large diff hides regressions | High | Bugs ship | One module at a time with tests green after each; three PRs; reviewers on migrations first |
| The external catalog repository still has old-format files | Certain | Seeding stops with an error | Task F1.4b: convert it on a `food-model` branch, test with `KH_CATALOG_GITHUB_REF`, merge before the real deploy; the error names the missing column |
| Catalog gaps (a recipe needing a missing food) | Medium | Recipe fails to seed | The complete-catalog test fails the build instead |
| PR #32 and F1 conflict | Medium | Rework | Merge #32 first; F1 starts from main |
| Portion foods blur the quantity model | Low | Odd amounts | `portions` behaves exactly like today's dish portions; no conversions |

## Progress
- **F1 (food model): implemented** (see `.claude/PRPs/reports/kitchenhelper-food-model-f1-report.md`). Not yet in F1, moved to F2: the **complete** catalog (output foods for the 12 recipes and the cooked staples' recipes); F1 converts the starter files to the new format and checks every recipe line against `foods.csv`.
- **F2 (recipe outputs): implemented** (PR #34, report `kitchenhelper-food-model-f2-report.md`).
- **F3 (buy food, planned cooked food): implemented** (report `kitchenhelper-food-model-f3-report.md`).

## Notes
- This supersedes the Part B section of `kitchenhelper-smart-suggestions.plan.md` (outputs on recipes, planned output in the balance); that plan's Part A is done (PR #32).
- An earlier sentence in the PRD says there is "no link between recipes": still true. A recipe links to foods (inputs and an output), never to another recipe.
- Estimated effort: F1 is the heavy one (migration plus a repository-wide rename); F2 and F3 are ordinary feature work on the new model.
