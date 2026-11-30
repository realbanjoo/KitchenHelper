# Plan: Recipes (Phase 3)

## Summary
A new `recipes` app holds recipes tied to the ingredient and tool catalogs. Admins write catalog recipes (and the 12 starter recipes load from the private catalog repository at seeding); each household can also write its own custom recipes, or copy a catalog recipe to change it. A recipe has servings, times, "keeps" days, ingredient lines in each ingredient's own unit (with an optional display measure such as "3 yogurt pots"), steps and the tools it needs. The recipe page scales amounts to the servings you want and shows which needed tools the household owns. Households can export and import their custom ingredients and recipes as an Excel workbook.

## User Story
As a member of a household, I want a recipe catalog tied to the ingredient catalog (and my own recipes next to it), so that later the meal plan and grocery list can compare recipes with what I have.

## Problem → Solution
Households can track stock and tools but have no recipes → recipes exist in the catalog and per household, with ingredients that match catalog entries in either language, steps, tools and keeps days; custom recipes can be written, copied, exported and imported.

## Metadata
- **Complexity**: XL (new app, 6 models, seeding of 4 files, forms with line formsets, workbook import/export). The plan splits it so each checkpoint ships on its own; checkpoint H (workbook) may land in a follow-up PR if needed.
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 3 — Recipes (runs with Phase 2, which is complete; depends on Phase 1)
- **Estimated Files**: about 45 (22 source and template files, 16 test files, plus edits)

---

## Decisions and assumptions made in this plan

The PRD fixes most of the scope. Where it left a question open, this plan takes the PRD's own proposal or the simplest choice. Change any of these before or during review.

| # | Decision | Source |
|---|---|---|
| D1 | One `Recipe` model: `household` empty = catalog recipe (has a unique `key`, both names required), `household` set = that household's custom recipe (no key, at least one name). | New |
| D2 | Catalog recipes load from four files (`recipes.csv`, `recipe_ingredients.csv`, `recipe_steps.csv`, `recipe_tools.csv`) after ingredients and tools. Each recipe is created whole and only if every line is valid and every referenced key exists; an invalid recipe is reported and skipped. A recipe whose key already exists is never overwritten. | PRD, starter README |
| D3 | Admins write catalog recipes in the Django admin (inline lines). Users cannot edit catalog recipes; they can **copy** one into their household and edit the copy. | PRD + new |
| D4 | Custom recipes are single-language: one name, one text per step, one note and measure name per line, stored in the `_en` field (display falls back to the other language when one is blank). Phase 8 asks the admin for the missing language at merge. | PRD (custom items need one name) |
| D5 | A recipe line names its ingredient by typing (browser suggestions); the server resolves the name, accent- and language-insensitively, to a catalog or household custom ingredient. The amount is always in that ingredient's own unit; level ingredients carry no amount. | PRD quantity model |
| D6 | Catalog recipes use only catalog ingredients and catalog tools. Custom recipes may also use the household's custom ingredients and custom tool names. Enforced in services (a database check cannot see the recipe's scope). | PRD |
| D7 | Scaling is display only: the recipe page takes `?servings=` and scales amounts and display measures; nothing scaled is stored. | PRD |
| D8 | A missing required tool is shown as a warning on the recipe page and never blocks anything; an optional one is shown quietly. The household's owned-tool list from Phase 2 is the source. | PRD |
| D9 | The tab bar becomes Stock, Recipes, Tools, Members. | New |
| D10 | Workbook = one `.xlsx` with sheets Ingredients, Recipes, Lines, Steps, Tools. Read with `openpyxl` (read-only) plus `defusedxml`, size and row limits, no formulas evaluated, formula-looking cells neutralised on export. Imports only create custom items for the importing household; applying anything to the catalog stays admin-only (Phase 8). CSV is not offered to users. | PRD decisions |
| D11 | Deleting a custom recipe is allowed now. Phase 4 must handle plans that refer to a deleted recipe. | New |
| D12 | Limits: 500 custom recipes per household; 80 ingredient lines, 80 steps, 30 tool lines per recipe; names 120 characters, steps 1,000, notes 200. | Same reasoning as the Phase 2 caps |
| D13 | No stock matching on the recipe page ("you have enough"). Shortfalls belong to Phase 4. | PRD phase scope |

---

## UX Design

### Before
```
Household pages: Stock, Tools, Members. No recipes anywhere.
```

### After
```
┌ Recipes ─────────────────────────┐   ┌ Spaghetti Bolognese ───────────┐
│ [ search recipes…        ]       │   │ 4 servings  [-] [+]            │
│ [All][Mine][Catalog]             │   │ 15 min prep · 40 min cook      │
│ Spaghetti Bolognese   catalog  › │   │ Keeps 3 days in the fridge     │
│ Ratatouille           catalog  › │   │ Ingredients                    │
│ My lemon cake         mine     › │   │  400 g  Pasta                  │
│ [+ New recipe]                   │   │  1 piece Onion                 │
├──────────────────────────────────┤   │  Salt                          │
│ Stock | Recipes | Tools | Members│   │ Tools   ✔ Pan   ⚠ Missing: Pot │
└──────────────────────────────────┘   │ Steps  1 … 2 …                 │
                                       │ [Copy to my recipes]           │
                                       └────────────────────────────────┘
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Tab bar | 3 tabs | 4 tabs, Recipes second | D9 |
| Recipe list | none | Catalog and own recipes, search, filter | |
| Recipe page | none | Scaled amounts, steps, tools with owned or missing | D7, D8 |
| Custom recipe | none | Create, edit, delete, copy a catalog recipe | D3 |
| Admin site | Ingredients, Tools | Also Recipes with inline lines | D3 |
| Seeding | ingredients and tools | plus recipes (12 starter recipes) | D2 |
| Import and export | none for users | Workbook of custom items and recipes | D10 |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `docs/development.md` | all | Conventions (services hold rules, views thin, mixin, tests first, annotate, files under 800 lines) |
| P0 | `inventory/services.py` | 37-110, 143-185, 265-300 | Service pattern, limits, `check_access`, `clean_name`, `validated_quantity`, custom ingredients |
| P0 | `inventory/views.py` | 43-110 | `StockPageView`, `_user`, `fail`, search view |
| P0 | `catalog/seeding.py` | 19-110 | `DatasetReport`, `SeedReport.lines`, `seed_catalog`, the dataset list |
| P0 | `catalog/csv_io.py` | 43-135, 195-270 | `RowError`, `ParseResult`, `_records`, row parsing, sanitising |
| P0 | `catalog/models.py` | 17-100 | `Ingredient` (unit, `always_available`), `Tool`, `name_for` |
| P1 | `inventory/models.py` | 40-80, 204-240 | `CustomIngredient`, `OwnedTool` (what a custom recipe line may point at) |
| P1 | `inventory/search.py` | all | `normalize`, accent-insensitive matching to reuse |
| P1 | `inventory/tools.py` | 29-110 | `tools_for_household` (owned status for the recipe page) |
| P1 | `inventory/defaults.py` | 30-90 | `format_quantity`, `plain_decimal` |
| P1 | `starter-catalog/README.md` and the four recipe CSV files | all | The exact file format to load |
| P1 | `households/templates/households/_tabs.html`, `household_base.html` | all | Tab bar |
| P2 | `tests/inventory/conftest.py`, `test_stock_views.py` | 1-60 | Fixtures and view-test style |
| P2 | `inventory/admin.py`, `catalog/admin.py` | all | Admin registration patterns |
| P2 | `tests/e2e/test_inventory.py` | all | Browser journey style |

## External Documentation

| Topic | Source | Key Takeaway |
|---|---|---|
| Reading .xlsx safely | openpyxl docs ("Security" notes) | KEY_INSIGHT: openpyxl does not protect against XML bombs by itself; installing `defusedxml` makes it use a safe parser. APPLIES_TO: workbook import. GOTCHA: also cap the compressed and uncompressed size of the zip before opening, and use `read_only=True`. Confirm the exact guidance at implementation time. |
| Formula injection | OWASP "CSV Injection" | KEY_INSIGHT: cells starting with `=`, `+`, `-`, `@`, tab or CR can run as formulas in a spreadsheet; Phase 1 already neutralises them in CSV export (`sanitize_cell`). APPLIES_TO: workbook export; import must treat any cell as text. |
| Django formsets | Django docs | KEY_INSIGHT: `formset_factory` with `extra` and `can_delete` gives repeated rows; validate each row and reuse the form errors. |

---

## Patterns to Mirror

### NAMING_CONVENTION
```python
# SOURCE: inventory/services.py:143 (add_stock) and docs/development.md
@transaction.atomic
def add_stock(*, actor: User, household: Household, ingredient: ..., amount: ..., ...) -> StockItem:
```
Keyword-only service functions with `actor` and `household`; PascalCase models; one app per domain; limits as module constants (`MAX_*`).

### ERROR_HANDLING
```python
# SOURCE: inventory/errors.py, inventory/views.py (StockPageView.fail)
class InventoryError(DomainError): ...
def fail(self, request, error):
    if isinstance(error, PermissionDeniedError): raise PermissionDenied from error
    messages.error(request, str(error))
```
Domain errors carry user-safe, translated messages; views turn them into messages; permission errors become 403.

### LOGGING_PATTERN
```python
# SOURCE: inventory/services.py (after create)
logger.info("stock added", extra={"household_id": str(household.pk), "item_id": item.pk})
```
Ids only, never names or text.

### SERVICE_PATTERN
```python
# SOURCE: inventory/services.py:99 (clean_name) and :143
def clean_name(name: str, *, missing: str) -> str:
    cleaned = name.strip()
    if not cleaned: raise InvalidQuantityError(missing)
    if len(cleaned) > MAX_NAME_LENGTH: raise InvalidQuantityError(...)
```
Validate inside the service (the HTML limits can be bypassed), check access first, write in `transaction.atomic`.

### CSV_PARSING
```python
# SOURCE: catalog/csv_io.py:112-134 (_records) and :236-249 (parse_ingredients)
for line, record in _records(text, required_columns):
    if record is None: errors.append(RowError(line, "row", _("This row has the wrong number of fields."))); continue
    row, row_errors = _ingredient(line, record, seen)
```
Rows are validated one by one; bad rows are reported with line and field; a file-level problem raises `CatalogFileError`.

### SEEDING
```python
# SOURCE: catalog/seeding.py:80-110
DATASETS = (Dataset("ingredients", "ingredients.csv", _load_ingredients), ...)
def seed_catalog(source) -> SeedReport:  # stops at the first unusable file; never overwrites
```

### HOUSEHOLD_VIEW
```python
# SOURCE: inventory/views.py:50-75
class StockPageView(HouseholdMemberRequiredMixin, View):
    active_tab = "stock"
    def page(self, request, template, **context): ...
```

### TEST_STRUCTURE
```python
# SOURCE: tests/inventory/test_stock_views.py:1-40 and tests/inventory/conftest.py
pytestmark = [pytest.mark.integration, pytest.mark.django_db]
def test_another_households_stock_is_never_shown_and_outsiders_get_a_404(...)
```
Sentence-style test names, fixtures `ana`, `marc`, `household`, `other_household`, catalog fixtures; an isolation test for every household page.

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `recipes/__init__.py`, `apps.py` | CREATE | New app |
| `recipes/models.py` | CREATE | `Recipe`, `RecipeIngredient`, `RecipeStep`, `RecipeTool` |
| `recipes/migrations/0001_initial.py` | CREATE | Generated |
| `recipes/errors.py` | CREATE | `RecipeError` family |
| `recipes/scaling.py` | CREATE | Pure: scale amounts and display measures |
| `recipes/csv_io.py` | CREATE | Parse the four catalog recipe files into validated data |
| `recipes/seeding.py` | CREATE | Load recipes after ingredients and tools |
| `recipes/services.py` | CREATE | Custom recipe rules: create, update, delete, copy; line resolving |
| `recipes/queries.py` | CREATE | List and detail read models |
| `recipes/forms.py` | CREATE | Recipe form and line formsets |
| `recipes/views.py` | CREATE | List, detail, create, edit, delete, copy |
| `recipes/urls.py` | CREATE | Under `h/<uuid>/recipes/` |
| `recipes/admin.py` | CREATE | Catalog recipes with inlines |
| `recipes/templates/recipes/*.html` | CREATE | list, detail, form, delete confirmation, workbook pages |
| `recipes/workbook.py`, `workbook_views.py` | CREATE (checkpoint H) | Read and write the workbook |
| `catalog/seeding.py` | UPDATE | Run the recipe loader after tools; report line |
| `catalog/management/commands/seed_catalog.py`, `catalog/admin.py` | UPDATE | Show the recipes report |
| `households/templates/households/_tabs.html` | UPDATE | Recipes tab |
| `core/static/core/app.css` | UPDATE | Recipe rows, scaler, tool warnings |
| `kitchenhelper/settings.py`, `urls.py`, `pyproject.toml` | UPDATE | Install, route, dependencies (`openpyxl`, `defusedxml`), coverage, mypy |
| `previewctl/catalog_report.py` | UPDATE | Understand the `recipes:` line (and keep the verdict logic) |
| `docs/development.md`, `README.md`, `starter-catalog/README.md` | UPDATE | New app and file notes |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | French strings |
| `tests/recipes/…` (about 14 files), `tests/e2e/test_recipes.py` | CREATE | Tests first |

## NOT Building
- Meal plans, "cook this recipe" subtraction, prepared dishes from cooking (Phase 4); grocery lists (Phase 5); suggestions and component recipes (Phase 6).
- Stock matching on the recipe page ("you have 3 of 4 ingredients").
- Recipe import from a URL; sharing recipes between households.
- Household measures per ingredient (tablespoon, cup) and unit conversion.
- Admin CSV import or export of recipes, and merging custom recipes into the catalog (Phase 8); recipe photos; ratings; nutrition.
- User CSV import or export (workbook only, by decision).

---

## Step-by-Step Tasks

Checkpoints: A (1-4), B (5-8 seeding), C (9-12 custom recipe rules), D (13-16 pages), E (17-19 editing), F (20-21 navigation and tools), G (22-25 admin, French, docs, browser, review), H (26-29 workbook). Commit and push after each checkpoint with `./scripts/checks.sh` green. Every task: test first, watch it fail.

### Task 1: App skeleton
- **ACTION**: Create the `recipes` app and register it.
- **IMPLEMENT**: `recipes/__init__.py`, `apps.py` (`RecipesConfig`), empty `urls.py` (`app_name = "recipes"`), `tests/recipes/__init__.py`; add `"recipes"` after `"inventory"` in `INSTALLED_APPS`; route `path("", include("recipes.urls"))`; add `recipes` to coverage `source` and `recipes.*` to the strict mypy list in `pyproject.toml`.
- **MIRROR**: Phase 2 Task 1 (`inventory/apps.py`).
- **VALIDATE**: `./scripts/checks.sh` still passes.

### Task 2: Errors and limits
- **ACTION**: `recipes/errors.py` and constants.
- **IMPLEMENT**: `RecipeError(DomainError)`, `InvalidRecipeError`, `UnknownIngredientError`, `ScopeError` (catalog recipe using a custom item), `LimitReachedError`, `RecipeNotFoundError`. Limits in `recipes/services.py` (D12).
- **MIRROR**: `inventory/errors.py`.
- **VALIDATE**: covered by later tests.

### Task 3: Models and migration
- **ACTION**: Create the four models.
- **IMPLEMENT**:
  - `Recipe(household FK null, key CharField null unique-when-set, name_en, name_fr, servings PositiveSmallInteger, prep_minutes/cook_minutes/keeps_days PositiveSmallInteger null, created_at, updated_at)`. Constraints: catalog (household null) needs a key and both names non-blank; custom (household set) has no key and at least one name; `servings >= 1`; `UniqueConstraint(Lower("name_en"), "household", condition=household not null)` so custom names are unique per household ignoring case. `display_name` property via `pick_name`.
  - `RecipeIngredient(recipe FK CASCADE related_name "ingredients", position, ingredient FK catalog.Ingredient PROTECT null, custom_ingredient FK inventory.CustomIngredient PROTECT null, quantity Decimal(10,3) null, measure_quantity Decimal null, measure_en, measure_fr, note_en, note_fr)`. Exactly one ingredient reference; `quantity >= 0`; a display measure needs both a quantity and a name; ordering by position.
  - `RecipeStep(recipe FK, position, text_en, text_fr)`; at least one text non-blank.
  - `RecipeTool(recipe FK, tool FK catalog.Tool PROTECT null, custom_name blank, required bool default true)`; exactly one of tool or custom name; unique per recipe.
- **MIRROR**: `inventory/models.py` (`CustomIngredient` and `StockItem` constraints).
- **GOTCHA**: `CustomIngredient` deletion must be blocked while a recipe uses it (`PROTECT`); the household cascade removes the household's recipes. Add an index on `(household, name_en)`.
- **VALIDATE**: `tests/recipes/test_models.py` (first): each constraint rejects its bad case, catalog and custom shapes both accepted, case-insensitive names, cascade and protect behaviour.

### Task 4: Scaling (pure)
- **ACTION**: `recipes/scaling.py`.
- **IMPLEMENT**: `scale_amount(amount, from_servings, to_servings) -> Decimal` (exact decimal math, three decimals, round half up), `scale_for_display(...)` rounding count items to sensible fractions (quarters) and weights to whole grams above 20 g; a `ScaledLine` frozen dataclass (label, amount text, measure text, note).
- **MIRROR**: `inventory/defaults.py` (pure helpers, `format_quantity`).
- **GOTCHA**: never divide by zero servings; scaled values are display only (D7).
- **VALIDATE**: `tests/recipes/test_scaling.py`: doubling, halving, odd servings (3 from 4), count fractions (0.25 item), rounding, measures scale too, servings limits.

**Checkpoint A**: checks green, commit `feat: add the recipes app with models and scaling`, push.

### Task 5: Parse the four recipe files
- **ACTION**: `recipes/csv_io.py`.
- **IMPLEMENT**: `RecipeData` (frozen: key, names, servings, times, keeps, ingredient lines, steps, tool lines) and `parse_recipe_files(recipes, ingredients, steps, tools) -> BundleResult(recipes, errors)`. Reuse `catalog.csv_io._records` and `RowError` (make `_records` public as `read_records`). Validate: key pattern, both names, servings 1-100, times and keeps whole numbers, quantity a decimal with at most 3 places, blank for level ingredients (checked later against the DB), measure triple all-or-nothing, step numbers consecutive from 1, `required` true/false, duplicate keys. Errors carry the file name in the field (`recipe_ingredients.csv:quantity`).
- **MIRROR**: `catalog/csv_io.py` (`_ingredient`, `parse_ingredients`).
- **GOTCHA**: a recipe with any bad line is dropped whole (D2); report every problem found, not just the first; a line for an unknown recipe key is an error.
- **VALIDATE**: `tests/recipes/test_csv_io.py`: the starter files parse with no errors; each bad case reported with file and line; one bad line drops only its recipe.

### Task 6: Seed recipes
- **ACTION**: `recipes/seeding.py`.
- **IMPLEMENT**: `seed_recipes(source) -> DatasetReport`: fetch the four files, parse, then in one transaction per recipe check every `ingredient_key` and `tool_key` exists, that a level ingredient has no quantity and an amount ingredient has one, that always-available ingredients are allowed (they appear in recipes), then create the recipe and its lines. An existing key is counted as "already there" and left alone; lines are added only to a catalog recipe that has none of that kind yet.
- **MIRROR**: `catalog/seeding.py` (`_load_ingredients`, never overwrite).
- **GOTCHA**: unknown keys are reported as row errors, not exceptions; the whole seeding must stay idempotent (run twice, same result).
- **VALIDATE**: `tests/recipes/test_seeding.py`: all 12 starter recipes and their 100 lines, 45 steps and 57 tool lines load; second run adds nothing; an unknown ingredient drops that recipe only and is reported; an existing recipe is untouched.

### Task 7: Hook recipes into catalog seeding
- **ACTION**: Run `seed_recipes` as part of `seed_catalog`.
- **IMPLEMENT**: in `catalog/seeding.py::seed_catalog`, after the datasets, import `recipes.seeding.seed_recipes` lazily (avoids a circular import) and append its `DatasetReport`; the report line reads `recipes: N added, M already there, K invalid rows`. A missing recipe file stops seeding with the file named (like the others).
- **MIRROR**: `seed_catalog` loop.
- **GOTCHA**: `previewctl.catalog_report` must keep passing: it reads only the `ingredients:` and `tools:` lines.
- **VALIDATE**: updated `tests/catalog/test_seeding.py`; `tests/previewctl/test_catalog_report.py` extended with a recipes line.

### Task 8: Seed command and admin button show recipes
- **ACTION**: Surface the new report.
- **IMPLEMENT**: no code change beyond Task 7 if the report lines flow through; add tests that the command output and the admin "fetch" message include the recipes line.
- **VALIDATE**: tests in `tests/catalog/test_seeding.py` and `test_admin.py`.

**Checkpoint B**: checks green, commit `feat: load catalog recipes at seeding`, push.

### Task 9: Resolving ingredient and tool names
- **ACTION**: Turn typed names into references (D5).
- **IMPLEMENT** in `recipes/services.py`: `resolve_ingredient(household, text) -> Ingredient | CustomIngredient` using `inventory.search.normalize`: exact normalised match on a catalog ingredient's English or French name, or a household custom ingredient's name (catalog first); `UnknownIngredientError` with a helpful message otherwise; `resolve_tool(household, text) -> (Tool | None, custom_name)`.
- **MIRROR**: `inventory/search.py`.
- **GOTCHA**: ambiguous names (two matches) prefer the catalog one; always-available ingredients (water) are allowed in recipes.
- **VALIDATE**: `tests/recipes/test_resolving.py`: both languages, accents, case, custom, unknown, other household's custom item is unknown.

### Task 10: Line validation rules
- **ACTION**: One function that validates a recipe's lines.
- **IMPLEMENT**: `validated_lines(...)`: amount required and > 0 for weight, volume and count ingredients, forbidden for level ingredients; at most 3 decimals; display measure all-or-nothing; limits (D12); text lengths; catalog recipes may only reference catalog items (D6, `ScopeError`).
- **MIRROR**: `inventory/services.py::validated_quantity`.
- **VALIDATE**: `tests/recipes/test_line_rules.py`: every rule, both scopes.

### Task 11: Create, update, delete, copy
- **ACTION**: Rules for custom recipes.
- **IMPLEMENT**: `create_recipe(actor, household, data)`, `update_recipe(actor, household, recipe, data)` (replaces lines in one transaction, keeps the id), `delete_recipe(...)`, `copy_to_household(actor, household, recipe)` (catalog or own recipe copied with " (copy)" naming and de-duplicated names). `RecipeInput` is a frozen dataclass of cleaned values. All check access (`inventory.services.check_access`), lock the recipe, refuse to touch catalog recipes or another household's, enforce the 500-recipe cap and unique names.
- **MIRROR**: `inventory/services.py` (`add_stock`, `edit_stock`).
- **GOTCHA**: replacing lines must be atomic; never log names.
- **VALIDATE**: `tests/recipes/test_services.py`: create, rename conflict, update replaces lines, delete, copy of a catalog recipe keeps catalog lines, catalog recipes cannot be edited or deleted by users, another household's recipe is `RecipeNotFoundError`, outsider refused, cap reached.

### Task 12: Read models
- **ACTION**: `recipes/queries.py`.
- **IMPLEMENT**: `recipes_for_household(household, *, scope, query, language)` (catalog plus own, filtered and ordered by name in the active language, accent-insensitive search), `RecipeView` (recipe, scaled lines, steps, tools with owned status and `missing_required` list), `recipe_view(household, recipe_id, servings)`.
- **MIRROR**: `inventory/queries.py`, `inventory/tools.py::tools_for_household`.
- **GOTCHA**: constant number of queries; a household sees only catalog recipes and its own.
- **VALIDATE**: `tests/recipes/test_queries.py` including `django_assert_num_queries`.

**Checkpoint C**: checks green, commit `feat: recipe rules for custom recipes`, push.

### Task 13: List page
- **ACTION**: `RecipeListView` at `h/<uuid>/recipes/`.
- **IMPLEMENT**: search box (`type="search"`), chips All / Mine / Catalog, rows as whole-card links with a catalog or mine badge, empty states, a "New recipe" button.
- **MIRROR**: `StockListView`, `households/list.html` card links.
- **VALIDATE**: `tests/recipes/test_views.py`: members see catalog and own recipes only, search in both languages, filters, outsider 404, admin 200, empty states.

### Task 14: Detail page
- **ACTION**: `RecipeDetailView` at `recipes/<int:recipe_id>/`.
- **IMPLEMENT**: servings stepper (links with `?servings=`), times, keeps, ingredient lines (amount in the ingredient's unit, optional display measure, note; level ingredients without amount), steps, tools with owned and missing status (D8), buttons Edit and Delete for own recipes, "Copy to my recipes" for catalog ones.
- **GOTCHA**: invalid or huge `?servings=` falls back to the recipe's servings (clamp 1-100); another household's custom recipe is a 404.
- **VALIDATE**: view tests: scaling shown, level lines, missing required tool warns, optional tool quiet, copy button only on catalog recipes, other household's recipe 404.

### Task 15: Copy to my recipes
- **ACTION**: POST view.
- **IMPLEMENT**: `RecipeCopyView` (POST only) calls `copy_to_household`, redirects to the edit page of the copy with a message.
- **VALIDATE**: view tests: copy of a catalog recipe, of an own recipe, not of another household's.

### Task 16: Delete
- **ACTION**: Confirmation page and POST.
- **IMPLEMENT**: `RecipeDeleteView` (GET shows the confirmation, POST deletes; catalog recipes cannot be deleted by users).
- **MIRROR**: `households/views.py` confirmation pattern and `households/confirm.html`.
- **VALIDATE**: view tests.

**Checkpoint D**: checks green, commit `feat: recipe list and pages`, push.

### Task 17: Recipe forms
- **ACTION**: `recipes/forms.py`.
- **IMPLEMENT**: `RecipeForm` (name, servings, times, keeps), `IngredientLineForm` (ingredient text with `list` datalist, amount, measure amount and name, note), `StepForm` (text), `ToolLineForm` (tool text, required checkbox); formsets with 5, 3 and 3 empty rows and `can_delete`; amounts accept the French decimal comma; `enterkeyhint` set; datalist of catalog and own ingredient names in the active language.
- **MIRROR**: `inventory/forms.py`.
- **GOTCHA**: an empty row is ignored; a row with only an amount is an error; the formsets show extra empty rows again after a validation error.
- **VALIDATE**: `tests/recipes/test_forms.py`.

### Task 18: Create and edit pages
- **ACTION**: `RecipeCreateView`, `RecipeEditView`.
- **IMPLEMENT**: one page with the recipe fields and three line sections; "Save" is the first (Enter) button, "Save and add more rows" re-renders with more empty rows; errors shown per row; on success redirect to the detail page.
- **GOTCHA**: editing a catalog recipe is a 404 (users copy it instead); resolve names with Task 9 and show "Unknown ingredient: …" with a link to create a custom ingredient; keep submitted rows when errors occur.
- **VALIDATE**: view tests: create with catalog and custom ingredients, errors keep input, rename conflict, edit replaces lines, level ingredient with an amount is refused, French comma, isolation.

### Task 19: Custom ingredient shortcut
- **ACTION**: Link from the line form to the existing custom-item page.
- **IMPLEMENT**: "Not in the list? Add it as a custom item" link (opens `inventory:custom_new` with a `next` pointing back to the recipe form); support a safe `next` parameter (same-site only) in the custom-item view.
- **GOTCHA**: validate `next` with `url_has_allowed_host_and_scheme`.
- **VALIDATE**: tests for the link and for an external `next` being ignored.

**Checkpoint E**: checks green, commit `feat: write and edit custom recipes`, push.

### Task 20: Tab bar
- **ACTION**: Add Recipes to the tabs.
- **IMPLEMENT**: `_tabs.html` gets a second item and `grid-template-columns: repeat(4, 1fr)`; recipe pages set `active_tab="recipes"`; keep tab labels short for 320 px (Stock, Recipes, Tools, Members).
- **VALIDATE**: update `tests/inventory/test_tabs.py`; the 320 px browser check.

### Task 21: Tools hint and owned status
- **ACTION**: Make the missing-tool warning useful.
- **IMPLEMENT**: the recipe page links "Mark as owned" for a missing tool to the Tools page; custom tool names on a recipe match the household's custom tools by normalised name.
- **VALIDATE**: view tests.

**Checkpoint F**: commit `feat: recipes tab and tool status`, push.

### Task 22: Admin
- **ACTION**: `recipes/admin.py`.
- **IMPLEMENT**: `RecipeAdmin` with inlines for ingredients, steps and tools; list filter by scope (catalog or household); catalog recipes editable (this is how admins write them); custom recipes viewable; a validation hook (`clean`) that rejects a catalog recipe that uses a custom ingredient or tool.
- **MIRROR**: `inventory/admin.py`, `households/admin.py` inline formset validation.
- **VALIDATE**: `tests/recipes/test_admin.py`.

### Task 23: French and docs
- **ACTION**: Translate and document.
- **IMPLEMENT**: `makemessages`, add French strings, fill script; update `docs/development.md` (new app, scopes, seeding), `README.md`, `starter-catalog/README.md` (all-or-nothing recipe rule, line rule).
- **VALIDATE**: no empty `msgstr`; a test renders the recipe list in French.

### Task 24: Browser journey
- **ACTION**: `tests/e2e/test_recipes.py`.
- **IMPLEMENT**: seeded catalog recipe, open it, change servings, see tools status, copy it, edit the copy, create a custom recipe with Enter in a field, delete it; no sideways scroll at 320 px on list, detail and form.
- **VALIDATE**: `uv run pytest -m e2e`.

### Task 25: Review
- **ACTION**: Review the diff.
- **IMPLEMENT**: run the `code-reviewer`, `django-reviewer` and `security-reviewer` agents on `git diff origin/main...HEAD`; fix findings with tests; (checkpoint H is reviewed again if it lands).
- **VALIDATE**: reports read; fixes pushed.

**Checkpoint G**: commit `feat: recipe admin, French and browser test`, push.

### Task 26: Workbook format and writer
- **ACTION**: `recipes/workbook.py` (export).
- **IMPLEMENT**: `export_workbook(household) -> bytes` with sheets Ingredients (name, measured by, usual place, shelf life), Recipes (name, servings, prep, cook, keeps), Lines (recipe, ingredient, amount, measure amount, measure name, note), Steps (recipe, step, text), Tools (recipe, tool, required). Cells starting with `=`, `+`, `-`, `@`, tab or CR are prefixed with `'` (reuse `sanitize_cell`).
- **IMPORTS**: `openpyxl` (add `openpyxl` and `defusedxml` to dependencies).
- **VALIDATE**: `tests/recipes/test_workbook_export.py`: round trip with the importer, formula text neutralised, only this household's data.

### Task 27: Workbook reader
- **ACTION**: `read_workbook(data: bytes) -> ParsedWorkbook`.
- **IMPLEMENT**: refuse files over 2 MB compressed or 20 MB uncompressed (inspect the zip first), anything that is not `.xlsx` (macros `.xlsm`, `.xls`), more than 5 sheets, 5,000 rows per sheet or 50 columns; open `read_only=True, data_only=False`; every cell becomes text (formulas are never evaluated; a cell starting with `=` is an error row); return typed rows plus row errors with sheet and row number.
- **GOTCHA**: `defusedxml` must be installed so openpyxl uses it; never let a parse crash become a 500.
- **VALIDATE**: `tests/recipes/test_workbook_import.py`: good file, wrong type, zip bomb simulation, huge sheet, formulas, missing sheet, bad rows reported.

### Task 28: Import rules and pages
- **ACTION**: `import_workbook(actor, household, parsed)` and pages.
- **IMPLEMENT**: creates custom ingredients and custom recipes for the household in one transaction; names that already exist are skipped and reported; any invalid recipe is skipped whole; the same caps as Task 11; pages `recipes/export/` (download) and `recipes/import/` (upload, preview first, then "Import now"; "Check the file" is the default button like the admin import); nothing touches the catalog.
- **MIRROR**: `catalog/admin.py` import view (check then import), phase 3 services.
- **VALIDATE**: view and service tests: preview changes nothing, import creates, repeat import adds nothing, oversize upload refused, isolation.

### Task 29: Close out
- **ACTION**: Full validation, French, docs, review of checkpoint H, report, PRD update, archive plan, pull request.

---

## Testing Strategy

### Unit Tests
| Test | Input | Expected | Edge case? |
|---|---|---|---|
| scale 4 to 3 servings | 400 g | 300 g | yes |
| scale count | 1 item, 4 to 1 serving | 0.25 item | yes |
| parse starter files | the four CSV files | 12 recipes, no errors | |
| bad line drops its recipe | unknown ingredient key | that recipe skipped, others load | yes |
| level ingredient with amount | salt, 5 | refused | yes |
| resolve name | "blé", "Wheat flour" | the catalog ingredient | yes |
| workbook formula cell | `=cmd` | error row, never evaluated | security |

### Integration Tests
| Test | Expected | Edge case? |
|---|---|---|
| seed twice | second run adds nothing | yes |
| another household's recipe | 404 / `RecipeNotFoundError` | security |
| edit a catalog recipe as a user | 404 | security |
| copy then edit | copy changes, original untouched | |
| missing required tool | warning only | |
| query count | constant with 30 recipes | performance |
| oversize or invalid workbook | refused with a message | security |

### Edge Cases Checklist
- [ ] Empty catalog, no recipes, search with no match
- [ ] Maximum sizes: 80 lines, 80 steps, 500 recipes, long names
- [ ] Invalid input: letters in amounts, servings 0 or 10,000, unknown tool
- [ ] Concurrent edit of the same recipe (last save wins, never a half-saved recipe)
- [ ] Both languages and both themes; 320 px width
- [ ] An ingredient used by a recipe cannot be deleted (admin shows Django's protected message)
- [ ] Permission denied for outsiders; blocked users cannot sign in

---

## Validation Commands

### Static Analysis
```bash
./scripts/checks.sh
```
EXPECT: ruff, ruff format, mypy (strict on `recipes.*`), bandit, `manage.py check`, `makemigrations --check`, `compilemessages` clean.

### Unit and integration tests
```bash
uv run pytest -m "not e2e" tests/recipes tests/catalog tests/previewctl
```
EXPECT: all pass.

### Full Test Suite
```bash
./scripts/checks.sh
```
EXPECT: no regressions; coverage at or above 80%.

### Database Validation
```bash
KH_SECRET_KEY=$(python3 -c "print('d'*60)") KH_ALLOWED_HOSTS=localhost uv run python manage.py makemigrations --check --dry-run
```
EXPECT: no changes detected.

### Browser Validation
```bash
uv run pytest -m e2e
```
EXPECT: the recipe journey passes with no sideways scroll at 320 px.

### Manual Validation (on a Preview server, on a phone)
- [ ] The 12 starter recipes appear in French and English
- [ ] Change servings and see amounts scale
- [ ] A missing required tool shows a warning
- [ ] Copy a recipe, edit it, delete it
- [ ] Write a recipe with a custom ingredient
- [ ] Export the workbook, edit it in a spreadsheet app, import it back

---

## Acceptance Criteria
- [ ] All tasks completed (H may be a follow-up if stated in the PR)
- [ ] All validation commands pass
- [ ] Tests written first and passing; coverage at or above 80%
- [ ] No type, lint or bandit findings
- [ ] PRD success signal met: a recipe's ingredients match catalog entries, in either language
- [ ] Household isolation proven for every new page

## Completion Checklist
- [ ] Code follows discovered patterns (services, mixin, thin views)
- [ ] Domain errors carry user-safe messages; logs hold ids only
- [ ] Tests follow the fixture and naming style
- [ ] No hardcoded limits: named constants
- [ ] Docs and French strings updated
- [ ] Files stay under 800 lines
- [ ] No scope additions beyond "NOT Building"

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Writing a recipe on a phone is tedious (many lines) | High | High | Copy a catalog recipe, five rows at a time, Enter saves, "add more rows"; revisit with real use |
| Typed ingredient names fail to match | Medium | Medium | Browser suggestions, accent- and language-insensitive match, a clear error with a link to create a custom item |
| A recipe with one bad line blocks seeding noise | Low | Low | Drop only that recipe, report it, keep the rest |
| Workbook files are an attack surface (zip bombs, XML, formulas) | Medium | High | Size and row limits, `defusedxml`, read-only mode, nothing evaluated, tests for each |
| Deleting a recipe later breaks Phase 4 plans | Medium | Medium | D11: Phase 4 plans must handle it; documented |
| Two phases touch the tab bar and the seeding command | Low | Low | Small, tested edits |

## Notes
- Confidence for single-pass implementation: 7/10. The pieces reuse Phase 1 and 2 patterns; the least certain parts are the line formsets on a phone and the workbook reader's hardening (both covered by tests).
- Open PRD questions this plan settles with a proposal: workbook layout (D10), custom recipe language (D4), line units (D5). Open and not blocking: household measures per ingredient, optional tools on grocery lists, plan slot types, "keeps" granularity.
- The starter recipes (12) are rough defaults from general knowledge, as the starter README says.
