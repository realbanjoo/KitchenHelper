# Plan: Smart suggestions (Phase 6)

## Summary
Two parts, built and shipped in this order. **A. Use soon**: the Plan page **and the Stock page** show what in stock expires within 3 days and is not (fully) used by the plan, with recipes that would use it ("uses Milk, Spinach · missing 1") and an "Add to the plan" link that opens the existing add page pre-filled. **B. Cooked future stock**: a recipe can say what it makes (for example 600 g of Cooked rice); a planned cook adds that to the running balance, so a recipe that needs cooked rice is not reported short, and cooking it stores the output as ingredient stock.

## User Story
As a household cook, I want the app to point out what is about to expire and what I could cook with it, and to know that something I plan to cook will cover a need of another recipe, so that less food is wasted and the grocery list only lists what is really missing.

## Problem -> Solution
Expiry is only visible on the Stock page, and a need for a cooked staple is reported missing even when the plan cooks it -> the Plan page surfaces expiring stock with recipe ideas, and planned output counts as future stock.

## Decisions
- D1 (user, widened): suggestions appear on the **Plan page and the Stock page**. Plan: the full "Use soon" card. Stock: the same card above the list, and each line that expires soon gets a quiet "Cook with this" link that reloads the page with `?use=<ingredient>` so the card shows only ideas for that ingredient (with a "Show all" link back). Not on the Recipes page.
- D1b: the code lives in a new small app **`suggestions/`** (queries only, no models), because both `plans` and `inventory` show it and `inventory` must not import `recipes`. The views call `suggestions.queries.use_soon(household, only=None)`; `suggestions` depends on inventory, plans and recipes, never the reverse at module level (the two views import it inside the method, as `households` does for cross-app pages).
- D2 (user): cooked output uses an **optional output amount on the recipe** ("makes X of ingredient Y"). It is the one deliberate link (recipe -> ingredient, never recipe -> recipe).
- D3: "expiring soon" = `EXPIRING_SOON_DAYS` (3) or fewer days left and not yet expired. Expired lines are not suggested (the Stock page already flags them; cooking with them is not encouraged).
- D4: an expiring ingredient is **used by the plan** when the planned need for it (all planned cook/prep items, scaled) is at least what the expiring lines hold. Less than that: "about X would be left over". Nothing planned: "nothing in your plan uses it". Level ingredients count as used when any planned recipe line needs them.
- D5: recipe ideas = catalog recipes plus the household's own that are **not already planned**, scored by (a) number of expiring, not-fully-used ingredients they use, descending, (b) number of their ingredients missing from stock, ascending, (c) name. Top 5, each using at least one. Amounts are not matched, only presence; "missing" uses the existing balance at the recipe's own servings.
- D6: expiring prepared dishes not yet planned show as "Eat Lasagne (2 portions, tomorrow)" with a link to the existing "eat from stock" add page. On the Stock page a dish line that expires soon links to it directly (no `?use` filter for dishes).
- D7: suggestions are read-only and **never add anything**; the link opens the add form pre-filled (`?kind=cook&recipe=<id>`), the user saves. Nothing is dismissible in this phase.
- D8 (B): `Recipe.makes_ingredient` / `makes_custom_ingredient` (nullable FKs, same pattern as `RecipeIngredient`) and `makes_amount` (> 0, in the ingredient's unit, for the recipe's stated servings, scaled like lines). Level ingredients cannot be made. A check constraint keeps the three consistent.
- D9 (B): planned cook or meal prep items **add their output to the balance for every other item** (plan order does not matter: a sauce can be planned after the pasta that needs it); an item never uses its own output. Stock is drawn first, then planned output.
- D10 (B): what comes from the plan is shown, not hidden: the item shows "Cooked rice: from your plan (Rice batch)". The grocery list needs no change (it is derived from the shortages).
- D11 (B): cooking a recipe that makes an ingredient **stores that amount as stock of the ingredient** (pre-filled, editable, with place and expiry), through `add_stock`, so the next cook finds it and the balance stays true after the item is done. Stored dish portions still work independently (default 0 for a plain cook).
- D12 (B): catalog recipes may carry it through two optional `recipes.csv` columns, `makes_ingredient_key` and `makes_amount`; copying a recipe keeps them; the workbook import is not touched (still a follow-up).

## Metadata
- **Complexity**: Large (two shippable parts, about 25 files, 2 migrations)
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 6 Smart suggestions
- **Estimated Files**: Part A about 14, Part B about 17

## UX Design
### Before
```
Plan                [Add to the plan]
  Crepes   covered
  Soup     Short: Milk 500 ml
```
### After (Part A, Stock page)
```
Stock
Use soon   (same card as on the Plan page; "Ideas for Milk · Show all" after "Cook with this")
  Milk 800 ml   expires in 2 days     [Use] [Cook with this] [Edit] [Throw away]
```
### After (Part A, Plan page)
```
Plan                [Add to the plan]
Use soon
  Milk 800 ml, expires in 2 days: nothing in your plan uses it
  Spinach 200 g, expires tomorrow: about 150 g would be left over
  Ideas
    Spinach omelette  uses Spinach, Milk · missing 1     [Add to the plan]
    Creamy soup       uses Milk · missing 0              [Add to the plan]
  Eat soon: Lasagne (2 portions, tomorrow)               [Plan it]
Crepes ...
```
### After (Part B)
```
Rice bowl   Short: Chicken 300 g
            Cooked rice: from your plan (Rice batch)
```
### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Plan page | list only | "Use soon" card above the list when something expires | hidden when nothing expires |
| Stock page | list only | same card above the list; "Cook with this" on lines expiring within 3 days | `?use=<key>` limits the card to one ingredient |
| Recipe form | no output | optional "This recipe makes": ingredient + amount | below the tools section |
| Cook form | portions only | plus "Makes Cooked rice: 600 g, place, expires" row when the recipe makes something | pre-filled |
| Plan item | shortages only | adds "from your plan" lines | |

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `plans/coverage.py` (all) | the balance to extend (Part B) and `_needs_of` (Part A) |
| P0 | `plans/cooking.py:124-153,318-371`, `plans/cook_forms.py`, `plans/cook_views.py` | cook suggestion, storing, form |
| P0 | `plans/queries.py`, `plans/templates/plans/plan.html`, `_item.html`, `plans/views.py:128-160` | plan page and the add page pre-fill (`?kind=&recipe=&servings=`) |
| P0 | `inventory/defaults.py:17-30,78-95` (`EXPIRING_SOON_DAYS`, `expiry_status`), `inventory/queries.py` | expiry rules |
| P1 | `recipes/models.py` (Recipe, RecipeIngredient, constraints), `recipes/services.py`, `recipes/forms.py`, `recipes/templates/recipes/recipe_form.html`, `recipes/csv_io.py`, `recipes/seeding.py` | recipe field end to end |
| P1 | `recipes/queries.py:62-100` (`_visible`, `recipes_for_household`) | visible recipes |
| P1 | `inventory/services.py` (`add_stock`) | storing output |
| P2 | `tests/plans/test_coverage.py`, `tests/plans/test_cooking.py`, `tests/recipes/*`, `tests/groceries/helpers.py` | patterns and builders |

## Patterns to Mirror
- Pure engine + thin query (`plans/coverage.py`: `balance` is pure, `coverage` does the queries in a fixed number). New code: `plans/useup.py` (pure scoring functions + one query function), tested without the web layer.
- Services start with `check_access`, atomic, keyword-only; views thin with `HouseholdMemberRequiredMixin`.
- Recipe line resolution by name (either language) in `recipes/services.py` for the "makes" ingredient.
- Model constraints like `RecipeIngredient`'s exactly-one-ingredient `CheckConstraint`.
- i18n pipeline (`makemessages` -> `missing.py` -> `new_fr.py` -> `addfr.py` -> `fill_po.py` -> `compilemessages`); never a constant in `_()`.
- Tests first, files under 800 lines, every function annotated, English and French.

## Files to Change
| File | Action | Part |
|---|---|---|
| `suggestions/` (`__init__`, `apps.py`, `queries.py`, `templates/suggestions/_use_soon.html`) | CREATE: expiring stock, plan usage, recipe ideas, dish ideas, shared card; register in settings, `pyproject.toml` (mypy), `tests/test_runtime_imports.py` | A |
| `plans/queries.py`, `plans/views.py`, `plans/templates/plans/plan.html` | UPDATE: card on the plan page | A |
| `inventory/views.py`, `inventory/templates/inventory/stock.html` | UPDATE: card, "Cook with this" link, `?use=` | A |
| `core/static/core/app.css` | UPDATE: `.use-soon` card | A |
| `recipes/models.py` + `recipes/migrations/0004_recipe_makes.py` | UPDATE/CREATE: fields and constraint | B |
| `recipes/services.py`, `recipes/forms.py`, recipe form template, `recipes/queries.py` (detail shows it) | UPDATE | B |
| `recipes/csv_io.py`, `recipes/seeding.py`, `starter-catalog/recipes.csv` (+ README) | UPDATE: optional columns; a starter "Cooked rice" recipe | B |
| `plans/coverage.py` | UPDATE: outputs in `balance`, `Coverage.from_plan` | B |
| `plans/cooking.py`, `plans/cook_forms.py`, cook template | UPDATE: output row and `add_stock` | B |
| `plans/templates/plans/_item.html` | UPDATE: "from your plan" lines | B |
| `locale/fr/...`, `docs/development.md`, `README.md`, PRD row, `tests/...`, `tests/e2e/test_plan.py`, `tests/e2e/test_layout.py` | UPDATE | A+B |

## NOT Building
- No suggestions on the Recipes page (D1); no per-line page of its own for ideas (the Stock link only filters the card).
- No amount-aware matching of ideas, no dismiss/snooze, no notifications or email.
- No automatic plan changes; no reordering of the plan.
- No recipe-to-recipe links; no conversion between portions and grams beyond the recipe's own output amount.
- No workbook import/export of the output fields.
- No "expired food" suggestions.

## Step-by-Step Tasks

### Part A: Use soon

#### Task A1: Expiring stock and plan usage (pure, tests first)
- **ACTION**: create the `suggestions` app and `suggestions/queries.py`: `@dataclass(frozen=True) Expiring(key, label, item, amount_text, amount, days_left, status)`; `expiring_stock(household, today)` (one query on `StockItem` ingredient lines with `expiry_date` in `[today, today+3]`, amount lines with amount>0 and level lines not out, grouped by ingredient key, earliest date, summed amount); `planned_needs(entries, lines)` reuses `plans.coverage._needs_of` (make it public as `needs_of`) to total per key; `usage(expiring, needs) -> Usage` classifying each as `unused`, `partly` (leftover amount) or `used` (D4).
- **TESTS** (`tests/suggestions/test_queries.py`): window edges (today, +3, +4, yesterday), grouping of two lines, level ingredients, other households' stock ignored, unused/partly/used, always-available ingredients never listed, a fixed query count with 20 stock lines.

#### Task A2: Recipe and dish ideas
- **ACTION**: `ideas(household, usage, today)`: candidate recipes = visible recipes (`recipes.queries._visible` made public) that have a line for an unused/partly ingredient (one query), not already planned (`PlanEntry.recipe_id` of planned items); load all lines of the candidates in one query; score (D5) with `coverage.balance` on `stock_of(household)` at the recipe's own servings (`missing` count); return the top 5 as `Idea(recipe, label, uses: tuple[str,...], missing: int)`. Dish ideas (D6): `StockItem(kind=DISH)` expiring within the window and not referenced by a planned `STOCK` entry.
- **TESTS**: ordering by uses then missing then name; a planned recipe is not suggested; no idea when no expiring stock; French labels; limit 5; catalog and own recipes both appear; query count fixed with 30 recipes.
- **GOTCHA**: the name shown follows `recipe.name_for(get_language())`; never show a recipe of another household.

#### Task A3: Plan page card
- **ACTION**: `plans/views.PlanView` adds `use_soon = suggestions.queries.use_soon(household)` (None when nothing is expiring) to the context; the shared template `suggestions/_use_soon.html` is included above the planned list; each idea links to `plans:add?kind=cook&recipe=<id>`; each dish to `plans:add?kind=stock`. Heading `h2`, lines as a plain list, links are `button quiet`, no second filled button.
- **TESTS** (`tests/plans/test_views.py`): card absent with nothing expiring; shows unused / partly lines with "expires in N days / tomorrow / today"; idea link opens the add form pre-filled with the recipe; member-only; query count for the page stays bounded (assert max).
- **VALIDATE**: `uv run pytest tests/plans -q`.

#### Task A3b: Stock page card and "Cook with this"
- **ACTION**: `StockListView` passes `use_soon(household, only=request.GET.get("use"))` (the value is validated against the expiring ingredient keys, anything else is ignored); `stock.html` includes the same card above the list; a line whose `expiry_status` is `soon` and that is an ingredient gets `<a class="button quiet" href="?use=<key>#use-soon">Cook with this</a>`; a dish line that expires soon links to `plans:add?kind=stock`; when filtered the card says "Ideas for Milk" with a "Show all" link. The existing place filter chips keep working (the `use` parameter is added to, not replacing, `place`).
- **TESTS** (`tests/inventory/test_stock_views.py`): card absent with nothing expiring; present with the same content as on the Plan page; the link only on lines expiring within 3 days (not expired, not later, not levels at "out"); `?use=` filters ideas and a forged key is ignored; place filter and `use` combine; member-only; the query count stays bounded.
- **GOTCHA**: one filled button per page rule: the link is `quiet`; keep the stock row actions at 44 px and check the five-action row still wraps at 320 px in French.

#### Task A4: French, docs, e2e, review, commit (checkpoint A)
- i18n for the new strings (plural-aware "expires in %(n)d days"), `docs/development.md` Plans section, e2e: stock expiring milk, open Stock, see the card and tap "Cook with this", then open Plan, tap "Add to the plan", form pre-filled; 320 px in French for both pages (add the stock page with an expiring line to `test_layout.py`); `./scripts/checks.sh`; `django-reviewer` and `a11y-architect` on the diff; commit and push. **A can be merged on its own.**

### Part B: Cooked future stock

#### Task B1: Recipe fields
- **ACTION**: `Recipe.makes_ingredient`, `makes_custom_ingredient`, `makes_amount` (`DecimalField(10,3, null=True)`), constraint: all null, or exactly one ingredient and `makes_amount > 0`; model `clean()` rejects level ingredients; migration `0004`. `recipes.services.RecipeInput` gains `makes: MakesInput | None` (name text, amount), resolved like a line (either language, accents ignored, own custom ingredient allowed, always-available and level refused with a clear message).
- **TESTS**: constraint rejects amount without ingredient and two ingredients; level refused; resolution in French and English; copy keeps it; custom ingredient of another household refused.

#### Task B2: Recipe form and page
- **ACTION**: optional fields "This recipe makes" (ingredient name with the same autocomplete as lines) and "Amount" with its unit (for the stated servings); recipe detail shows "Makes 600 g of Cooked rice". Field errors follow the existing form pattern (summary + `aria-invalid`).
- **TESTS**: create, edit, clear, invalid amount, decimal comma in French; page shows it.

#### Task B3: Catalog files
- **ACTION**: optional `recipes.csv` columns `makes_ingredient_key`, `makes_amount` (both or neither; unknown key -> row error; level or always-available ingredient -> row error); seeding stores them; add one starter recipe "Cooked rice" (makes 600 g of `cooked_rice`, 4 servings) and update the starter README.
- **TESTS**: parse with and without the columns (old files still load), error cases, seeding, the starter file parses clean.

#### Task B4: Planned output in the balance
- **ACTION**: `coverage.balance(items, stock, outputs=...)` where `outputs` maps an item id to `(key, amount)` pairs (scaled with `scale_amount(makes_amount, recipe.servings, entry.servings)`); algorithm: keep a `future` pool per key = sum of outputs of all planned producing items; before an item is processed subtract its own output from `future`, after processing put it back; an item takes from stock first, then from `future`; shortages are computed on what remains. `Shortage`/`Coverage` gain `from_plan: tuple[FromPlan(label, text, sources)]` listing what other items will provide. `coverage()` loads the producing recipes' `makes_*` with the existing recipe query (no extra query per item).
- **TESTS** (`tests/plans/test_coverage.py`): need covered by another item's output (either plan order); partly covered leaves a shortage; an item never uses its own output; two consumers share one output; stock is used before planned output; done items produce nothing; deleted recipe produces nothing; level ingredient output impossible; fixed query count; grocery list drops the covered need (`tests/groceries/test_queries.py`).
- **GOTCHA**: `balance` stays pure and deterministic (order by entry pk); keep `signature` of the grocery list unchanged (it is derived from shortages, which now shrink).

#### Task B5: Show it on the plan
- **ACTION**: `ItemView.from_plan` and a line in `_item.html`: "Cooked rice: from your plan (Rice batch)"; the covered badge logic counts these lines as covered.
- **TESTS**: view shows the line, hides the shortage, still shows tools separately.

#### Task B6: Cooking stores the output
- **ACTION**: `cook_suggestion` returns `makes: MakesSuggestion | None` (label, amount scaled to the portions cooked, unit, place = ingredient default place, expiry = today + `recipe.keeps_days` else the ingredient's shelf life); `CookForm` adds optional `makes_amount`, `makes_location`, `makes_expiry` (pre-filled, only when the recipe makes something); `cook_entry` calls `inventory.services.add_stock` for it when the amount is above 0 (so `accepted_default` is recorded) before `finish`; the result and message list it ("Stored: Cooked rice 600 g"). The cook form's stale-protection signature includes the makes row.
- **TESTS** (`tests/plans/test_cooking.py`): suggestion scaled with servings; confirming stores one ingredient lot with place and expiry; amount 0 or empty stores nothing; edited amount respected; both output and prepared portions can be stored together; all-or-nothing on error; a second recipe cooked right after finds the stock (no shortage, consumption order intact); French decimal comma; history logs "Added" with the translated ingredient name.

#### Task B7: Docs, French, e2e, review, commit (checkpoint B)
- i18n strings; `docs/development.md` (Plans: "planned output" rule, recipe fields), README status, PRD Phase 6 -> complete with report; e2e journey: plan "Rice batch" and "Rice bowl" -> bowl not short of cooked rice -> cook the batch -> stock shows Cooked rice -> cook the bowl; layout test includes a recipe form with the new section at 320 px in French; `./scripts/checks.sh`; reviewers (`django-reviewer`, `a11y-architect`, `silent-failure-hunter`); report `.claude/PRPs/reports/kitchenhelper-smart-suggestions-report.md`; archive the plan. **B is a separate PR from A.**

## Testing Strategy
| Test | Expected |
|---|---|
| expiring window | today..+3 listed, yesterday and +4 not |
| plan uses expiring ingredient fully | not flagged |
| plan uses part | flagged with leftover amount |
| nothing planned | flagged "nothing in your plan uses it" |
| ideas | ranked by expiring used, then missing, then name; planned recipes excluded; max 5 |
| output covers another item | no shortage, "from your plan" line |
| own output | never used by its own item |
| cook with output | ingredient stock added, editable, atomic |
| old catalog files | still load without the new columns |

### Edge Cases Checklist
- [ ] Household with no recipes, no stock, empty plan
- [ ] Ingredient expiring on several lines with different dates
- [ ] Output recipe planned twice (outputs add up)
- [ ] Output recipe edited or deleted while planned
- [ ] Servings of the planned item differ from the recipe's
- [ ] Custom ingredient as output; another household's custom ingredient refused
- [ ] Concurrent cooks (stock lock order unchanged: plan entry first, then stock lines)
- [ ] Permission denied for non-members (404)

## Validation Commands
```bash
export KH_SECRET_KEY=checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kitchenhelper-checks-data
uv run python manage.py makemigrations --check --dry-run
./scripts/checks.sh
uv run pytest -m e2e -q
```
EXPECT: no pending migrations, all green, coverage at least 80%.

## Acceptance Criteria
- [ ] A: the Plan page and the Stock page list expiring stock the plan does not use, with up to 5 recipe ideas and expiring dishes, nothing added automatically
- [ ] B: a need covered by another planned cook's output is not short and not on the grocery list; cooking stores the output as stock
- [ ] Old catalog and recipe data keep working; migrations safe on existing data
- [ ] French complete, 320 px clean, ruff, mypy, bandit clean, coverage at least 80%

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Ideas are noisy (everything uses salt) | Medium | Card ignored | Only ingredients that are expiring and unused count; level ingredients rank below amounts; top 5 only |
| Planned output counted but never cooked | Medium | Grocery list too short | Shown as "from your plan"; removing or finishing the item restores the shortage (derived, not stored) |
| Output amount wrong for the recipe | Medium | Wrong coverage | Optional field, shown on the recipe, editable at cooking |
| Balance change breaks Phase 4/5 behaviour | Low | Wrong shortages | Existing coverage and grocery tests stay green; new tests for the new paths |
| Two PRs touch `plan.html` and `_item.html` | Low | Conflicts | A merges before B starts |
| `inventory` importing suggestions breaks its layering | Low | Cycles | Import inside the view method; `suggestions` is queries-only; add a runtime import test |

## Progress
- Part A (Use soon on Plan and Stock): implemented, see `.claude/PRPs/reports/kitchenhelper-smart-suggestions-part-a-report.md`.
- Part B (cooked future stock): not started.

## Notes
- Part A has no migration and no catalog change; ship it first so the friends can judge usefulness (the phase's success signal).
- The success metric "judged useful by the friends" needs real use: consider asking after a week.
