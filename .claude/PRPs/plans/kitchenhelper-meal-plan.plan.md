# Plan: Meal plan (Phase 4)

## Summary
A new `plans` app gives each household one running plan: a list of what it intends to cook and for how many portions. There are no weeks, days, times, slots or recurrence: the household adds recipes and portions when it decides to, and removes or edits them whenever. A planned item is one of four kinds: cook a recipe, a meal prep session, eat a prepared dish from stock, or a bought meal. For every cook or prep item the page shows what inventory does not cover (shortfall, kept as structured data: Phase 5 builds the grocery list from it, updated live as the plan and the stock change) and which required tools are missing. Confirming "Cooked" opens a pre-filled form (the recipe's amounts for the portions cooked, extra stock lines used, and prepared portions to store, splittable between places); the user validates or edits it, and only then does inventory change and the prepared portions land in the fridge with an expiry from the recipe's "keeps" days. Cooking never blocks when stock is short. Cooked items move to a short "Recently done" list.

## User Story
As a member of a household, I want to list what I intend to cook and for how many portions, and confirm what I cooked with amounts already filled in, so that my inventory stays true and the app can tell me what I am missing.

## Problem → Solution
Recipes exist (Phase 3) and stock exists (Phase 2) but nothing connects them: planning is done on paper and cooking never updates stock → one running list of recipes and portions with shortfall and missing-tool warnings, and a one-screen "Cooked" confirmation that the user validates or edits and that applies the agreed amounts to stock and creates prepared meals.

## Metadata
- **Complexity**: Large
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 4 - Meal plan
- **Estimated Files**: about 45 (about 20 app, 8 templates, 12 tests, plus edits to `inventory/`, `recipes/`, `households/`, CSS, docs, French catalog)

---

## Decisions (D1 to D14)

These resolve the PRD's open question "Which meal types does a plan slot have?" and the gaps the code exploration found. Decisions D2, D3, D8, D13 and D15 were set by the requester on 2026-12-01: plan what to cook and for how many portions, with no days, times, slots, weeks or recurrence; cooking never blocks; the tab bar is restructured later.

| # | Decision | Alternatives rejected | Why |
|---|---|---|---|
| D1 | A new app `plans` with one model `PlanEntry` (household, kind, recipe or free text, portions, status) | Several tables per kind; storing the plan inside `recipes` | One row is one planned item; kind decides which fields apply. Keeps recipes and inventory unaware of planning |
| D2 | **No weeks, days, times, slots or recurrence.** The plan is one running list per household, in the order items were added. The PRD's "weekly calendar" becomes a running list. Cost: nothing needs to know "when" | Day and meal slots; a week per page; recurring meals | Requester decisions (2026-12-01): plan what to cook and for how many portions, not when to eat; planning is not weekly and not recurrent |
| D3 | Kinds: `cook` (recipe and portions), `prep` (a meal prep session: recipe whose portions are all stored for later), `stock` (eat a prepared dish line), `bought` (free text and portions). **Eating out is dropped**: without a day it plans nothing and affects nothing; it is easy to add later | Merging cook and prep; keeping eating out | The PRD distinguishes cook and prep: prep defaults to storing all portions, cook to storing none |
| D4 | One plan page. Planned items come first, in the order added. Items that have been cooked, eaten or marked done move to a "Recently done" list (the last 10, collapsed); older ones are pruned automatically when a new one is added, so the table stays small | Weeks or dates; keeping every done item forever | Simple and bounded; the stock history already records what happened to the stock |
| D5 | Entries keep a **title snapshot** and the recipe link is `SET_NULL`. Deleting a recipe keeps its planned meals visible, marked "recipe removed", and not cookable | Block recipe deletion while planned; cascade delete | Never lose a plan silently; no change needed in `recipes` rules |
| D6 | **Shortfall is a running balance** over the plan: items take from stock totals one after the other **in the order they were added**, so two items needing the same flour cannot both count the same bag. Done items and items of other kinds are ignored. Always-available ingredients (water) are never short. A level ingredient counts as short only when its level is "out" or it has no stock line. The result is structured (ingredient, missing amount), so Phase 5 can turn it into grocery lines | Independent per-item check; reserving stock | "See whether inventory covers it" must not double count. No reservation: stock is untouched until cooking |
| D7 | Cooking takes ingredients **first-in expiry order** across lines (earliest expiry first, undated last), per the Phase 2 stock-model decision. New `inventory/consume.py` does it for one ingredient and an amount | Pick one line by hand per ingredient | Phase 2 promised this rule but only per-line "use" exists |
| D8 | If stock holds less than the agreed amount, cooking **takes what exists and never blocks**; the result message lists what was not in stock, and the shortfall already shows on the plan so Phase 5 can add it to the grocery list. The form shows "in stock: X" beside each amount. **Confirmed by the requester** | Refuse to cook | Inventory drifts from reality; the cook must never be stuck |
| D9 | Level ingredients have no amount in recipes, so the cook form offers an unchecked "one level lower" box per level ingredient (the PRD's manual-choice assumption) | Auto step down | PRD open question: manual choice |
| D10 | The cook form has three parts: ingredients used (amount per line, pre-filled and scaled; 0 skips a line), other stock lines used (any line, amount), and prepared portions to store (up to 3 rows, each with portions, place, expiry). Default rows: `prep` = all portions in the fridge, `cook` = 0 portions (everything eaten) | One portions field | PRD: portions confirmed or edited, splittable between locations; new expiry entered by hand; default expiry = today plus the recipe's keeps days |
| D11 | A prepared meal is a `StockItem` of kind dish with a new nullable `source_recipe` FK (`SET_NULL`, string reference `recipes.Recipe`). `move_stock` copies it when splitting. A new event kind `prepared` ("Prepared") logs it | Separate link table (loses the link when a line is split); no link (the PRD wants the source recorded, and Phase 6 needs it) | One FK is the simplest thing that survives splitting. The inventory migration depends on `recipes.0001`, which already depends on `inventory.0002`: no cycle |
| D12 | Marking a `bought` item done changes no stock in this phase (the PRD puts a bought ready meal on the grocery list and into stock when bought: Phase 5). `stock` items subtract the planned portions from the chosen dish line when eaten | Adding a dish on "done" for bought meals | Avoids duplicating Phase 5; an eaten dish already in stock is a normal `use_stock` |
| D13 | Navigation gets a fifth tab, **Plan** (Stock, Recipes, Plan, Tools, Members). Tab text must fit at 320 px in English and French (the existing browser test enforces it). **Restructuring the bar is deferred to Phase 5 (Groceries), as the requester decided** | Introduce a "More" tab now | YAGNI: build the answer when the sixth tab exists |
| D14 | Limits: 60 planned items per household, 10 kept in "Recently done", portions 1 to 100, free text 120 characters, note 200 | None | Same style as recipes and stock caps; bounded pages and cheap queries |
| D15 | **Cooked things are ordinary ingredients.** A recipe may use "cooked rice" or "cooked pasta" (already catalog ingredients) or a household's own custom ingredient for a sauce; `consume_ingredient` takes them in expiry order like any other, and the shortfall check treats them like any other. No link between recipes, no new line type. Matching a need against **cooked future stock** (what the plan will produce) is left to the grocery list (Phase 5) and Phase 6; until then a missing cooked thing is simply a shortfall that the grocery list will carry. Leftovers are entered by hand (stock add, or the "prepared portions" rows for dishes) | Component lines pointing to other recipes | Requester decision (2026-12-01): simpler, and uses the quantity and expiry model that already exists |

## UX Design

### Before
```
┌────────────────────────────────────────┐
│ Tabs: Stock | Recipes | Tools | Members │
│ Recipes: read a recipe, copy, edit      │
│ Stock: add / use / move / throw away    │
│ Nothing links the two. Planning and     │
│ cooking happen on paper; stock drifts.  │
└────────────────────────────────────────┘
```

### After
```
Phone (390 px)                         Cook screen (one page, one filled button)
┌──────────────────────────┐          ‹ Plan
│ Plan                     │          Cooked: Pancakes
│ [ Add to the plan ]      │          Portions cooked [ 4 ]
│                          │          Ingredients used (in stock)
│ ┌ Pancakes ─────────────┐│            Wheat flour [ 250 ] g   (800 g)
│ │ 4 portions · Cook     ││            Milk        [ 500 ] ml  (1 L)
│ │ ⚠ Short: flour 150 g  ││            Salt        [ ] a level lower
│ │ ⚠ Missing tool: pan   ││          Other stock used  [ pick a line ▾ ][ amount ]
│ │ [Cooked] Edit         ││          Prepared portions to store
│ └───────────────────────┘│            [ 0 ] in [ Fridge ▾ ] until [ date ]
│ ┌ Lentil stew ──────────┐│          [ Save: cooked ]  Cancel
│ │ 8 portions · Meal prep││
│ │ Covered by your stock ││          Desktop (1280 px): the same list as a card grid
│ └───────────────────────┘│          beside the side menu (Stock, Recipes, Plan, Tools, Members)
│ Recently done ▸          │
│ (nothing planned? an     │          The shortfall shown here is what Phase 5 turns
│  empty state with        │          into the grocery list, live.
│  "Add to the plan")      │
└──────────────────────────┘
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Tab bar | 4 tabs | 5 tabs, Plan third | Test enforces fit at 320 px, EN and FR |
| Recipe page | Read only | "Plan this" outline button opens the add form with the recipe filled | Keeps one filled button (Edit or Copy) |
| Stock page | Manual use only | Prepared dishes show "from <recipe>" | Small text under the name |
| History | Added, Used, Moved, Edited, Discarded | adds "Prepared" | |
| Cooking | Not possible | Pre-filled confirmation, nothing silent | Defaults accepted are logged (`accepted_default`) |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `inventory/removal.py` | 29-90 | `use_stock`: the line-level rule (locked line, event, zero removes line, level steps down) that `consume.py` extends |
| P0 | `inventory/services.py` | 38-66, 111-115, 184-224, 304-315 | `check_access`, `log_event`, `ensure_room_for_stock`, `add_dish`, `locked_item` |
| P0 | `inventory/models.py` | 62-132, 135-155 | `StockItem` constraints (dish shape), `EventKind` |
| P0 | `recipes/queries.py` | 1-140 | Scaled recipe lines, tool ownership: the shortfall and missing-tool code reuses these rules |
| P0 | `recipes/views.py` | 24-60, 130-215 | `RecipePageView`, form view pattern, safe `next` |
| P1 | `recipes/forms.py` | all | Formset factory, typed-name fields with `datalist`, `has_changed` |
| P1 | `recipes/scaling.py` | all | `scale_amount`, `tidy_amount`, `clamp_servings` |
| P1 | `inventory/defaults.py` | 32-135 | `format_quantity`, `format_portions`, `suggest_dish`, expiry helpers |
| P1 | `catalog/measures.py` | 44-68 | `Level`, `step_down` |
| P1 | `households/mixins.py` | all | `HouseholdMemberRequiredMixin`, `self.user`, `self.household` |
| P1 | `households/templates/households/_tabs.html`, `core/static/core/app.css` | tabs, layout | Fifth tab, wide-screen layout |
| P2 | `tests/recipes/test_edit_views.py`, `tests/inventory/test_services_use.py`, `tests/e2e/test_layout.py` | all | Test shapes to copy |
| P2 | `docs/design-direction.md` | all | Page shape rules for the new pages (back link, one filled button, cards) |

## External Documentation
No external research needed: the feature uses established internal patterns (Django models, services, formsets) and the standard library. There is no date logic: the plan has no dates.

---

## Patterns to Mirror

### NAMING_CONVENTION
// SOURCE: `recipes/errors.py`, `inventory/errors.py:1-12`
```python
"""Errors raised by inventory rules. Their messages are safe to show to users."""

from core.errors import DomainError


class InventoryError(DomainError):
    """Base class for inventory rule violations."""


class NotEnoughStockError(InventoryError):
    """More was used than the stock line holds."""
```
New: `plans/errors.py` with `PlanError(DomainError)`, `InvalidEntryError`, `EntryNotFoundError`, `AlreadyDoneError`, `LimitReachedError`.

### SERVICE_PATTERN
// SOURCE: `inventory/removal.py:29-45`, `recipes/services.py:331-367`
```python
@transaction.atomic
def use_stock(*, actor: User, household: Household, item: StockItem, amount: Decimal | None) -> StockItem | None:
    check_access(actor=actor, household=household)
    current = locked_item(household=household, item=item)
    ...
```
Keyword-only arguments; `check_access` first; re-read the row locked and scoped to the household; one transaction; one `log_event` per change.

### LOCKING_PATTERN
// SOURCE: `inventory/services.py:304-315`
```python
StockItem.objects.select_for_update(of=("self",))
    .select_related("ingredient", "custom_ingredient")
    .get(pk=item.pk, household=household)
```
`of=("self",)` because the joins are nullable (PostgreSQL cannot lock the nullable side of an outer join).

### LOGGING_PATTERN
// SOURCE: `inventory/removal.py:78`, `recipes/services.py` (end of `create_recipe`)
```python
logger.info("stock used up", extra={"household_id": str(household.pk)})
```
Ids only, never user text.

### VIEW_PATTERN
// SOURCE: `recipes/views.py:24-60`
```python
class RecipePageView(HouseholdMemberRequiredMixin, View):
    active_tab = "recipes"
    def page(self, request, template, **context): ...
    def url(self, name, **kwargs): return reverse(f"recipes:{name}", kwargs={"household_id": self.household.pk, **kwargs})
    def fail(self, request, error): ...   # PermissionDeniedError -> 404, else messages.error
```
`PlanPageView` mirrors it with `active_tab = "plan"`. Views stay thin: parse, call a service, redirect or re-render with the typed input kept.

### FORM_PATTERN
// SOURCE: `recipes/forms.py` (`_factory`, `ToolRowForm.has_changed`, `suggestions_for`)
Formsets are built with `formset_factory(..., max_num=cap, absolute_max=cap)`; typed names resolve in either language; blank rows are ignored; decimals use `localize=True` (French comma).

### TEST_STRUCTURE
// SOURCE: `tests/inventory/test_services_use.py:1-24`
```python
pytestmark = [pytest.mark.integration, pytest.mark.django_db]

def test_using_part_of_a_line_subtracts_it_and_logs_the_amount_used(ana, household, flour) -> None: ...
```
Shared fixtures (`ana`, `marc`, `household`, `other_household`, `flour`, `milk`, `onion`, `salt`, `water`, `pan`, `pot`) live in `tests/conftest.py`. Page tests use `client.force_login`, never the sign-in form (it is rate limited).

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `plans/__init__.py`, `apps.py` | CREATE | New app |
| `plans/models.py` | CREATE | `PlanEntry`, `Kind`, `Status` with DB constraints |
| `plans/migrations/0001_initial.py` | CREATE | Table, indexes, constraints |
| `plans/errors.py` | CREATE | Domain errors |
| `plans/pruning.py` | CREATE | Keeps "Recently done" to the last 10 items when a new one is added |
| `plans/services.py` | CREATE | Add, update, delete entries; mark done (bought, out); eat from stock; limits |
| `plans/coverage.py` | CREATE | Running-balance shortfall and missing tools for a list of entries |
| `plans/cooking.py` | CREATE | `cook_entry`: consume ingredients, extra lines, create prepared dishes, mark cooked |
| `plans/queries.py` | CREATE | Plan read model (planned items in added order, recently done, badges) in a fixed number of queries |
| `plans/forms.py` | CREATE | Entry forms per kind; cook form and its formsets |
| `plans/views.py`, `plans/cook_views.py` | CREATE | Plan page, add, edit, delete, mark done; cook and eat pages |
| `plans/urls.py`, `plans/admin.py` | CREATE | URLs under `h/<uuid>/plan/`; read-only admin list |
| `plans/templates/plans/*.html` | CREATE | `plan.html`, `add_kind.html`, `entry_form.html`, `cook.html`, `_entry_card.html` |
| `inventory/consume.py` | CREATE | `consume_ingredient` (first-in expiry order, clamps) and `add_prepared` |
| `inventory/models.py` | UPDATE | `StockItem.source_recipe`, `EventKind.PREPARED` |
| `inventory/migrations/0003_*.py` | CREATE | The FK and the choices change |
| `inventory/removal.py` | UPDATE | `move_stock` copies `source_recipe` when splitting |
| `inventory/queries.py`, `inventory/templates/inventory/stock.html` | UPDATE | Show "from <recipe>" under prepared dishes (select_related, still one query) |
| `recipes/queries.py` | UPDATE | Extract `tool_status(household, recipes)` (bulk, used by the recipe page and the plan) |
| `recipes/templates/recipes/detail.html` | UPDATE | "Plan this" outline button |
| `households/templates/households/_tabs.html`, `core/static/core/app.css` | UPDATE | Fifth tab; five columns on all widths; plan page styles |
| `kitchenhelper/settings.py`, `kitchenhelper/urls.py`, `pyproject.toml`, `tests/test_runtime_imports.py` | UPDATE | Register the app, strict typing list, coverage source, image packages |
| `tests/plans/*`, `tests/inventory/test_consume.py` | CREATE | Tests first for every task |
| `tests/inventory/test_tabs.py`, `tests/core/test_page_shape.py`, `tests/e2e/test_layout.py`, `tests/e2e/test_plan.py` | UPDATE / CREATE | Fifth tab, back link on plan sub pages, plan journey |
| `locale/fr/LC_MESSAGES/django.po`, `docs/development.md`, `README.md` | UPDATE | French strings, conventions for `plans/`, status |

## NOT Building
- Grocery list, shopping list of missing items, adding a bought meal to stock when bought (Phase 5).
- Suggestions from expiring stock (Phase 6).
- Links between recipes ("uses a portion of recipe B"). Decided against by the requester on 2026-12-01: cooked things are ordinary ingredients.
- Undoing a cooked entry (stock is corrected by hand, like any other mistake).
- Weeks, days, times or meal slots; recurring items, "copy last week", templates, reordering the list, drag and drop, calendar export, reminders, per-member assignment. Eating out as a planned item.
- Nutrition, cost.
- Workbook import/export (still the Phase 3 follow-up).
- Reserving stock for planned meals (the shortfall is a projection only).

---

## Step-by-Step Tasks

Write the test first (red), then the code (green), for every task. Checkpoints are commit and push points; each ends with `./scripts/checks.sh` green.

### Checkpoint A: stock rules and models

**Task 1: App skeleton and registration**
- **ACTION**: Create the `plans` package, register it.
- **IMPLEMENT**: `apps.py`; add to `INSTALLED_APPS`, `kitchenhelper/urls.py`, `pyproject.toml` (coverage source, strict mypy list `plans.*`, `plans.admin` exemption), `tests/test_runtime_imports.py` `IMAGE_PACKAGES`.
- **MIRROR**: how `recipes` was registered (`pyproject.toml:65,93-108`).
- **GOTCHA**: the runtime-imports test scans app code for development-only imports: use `from __future__ import annotations` and `TYPE_CHECKING` for `django_stubs_ext`.
- **VALIDATE**: `uv run python manage.py check`.

**Task 2: Inventory model additions**
- **ACTION**: Add `StockItem.source_recipe` and `EventKind.PREPARED`.
- **IMPLEMENT**: `source_recipe = ForeignKey("recipes.Recipe", null=True, blank=True, on_delete=SET_NULL, related_name="prepared_stock")`; the dish constraint still holds (the FK is allowed only on dishes: add `Q(kind="ingredient", source_recipe__isnull=True) | ...` to `stock_kind_references`); `PREPARED = "prepared", _("Prepared")`.
- **MIRROR**: `inventory/models.py:62-132`.
- **GOTCHA**: migration `inventory/0003` depends on `recipes/0001`; confirm `recipes/0001` depends on `inventory/0002` (it does), so there is no cycle. Run `makemigrations --check` in CI.
- **VALIDATE**: migration applies on a copy of a database that already has stock (test with a dish line created before the migration).

**Task 3: `move_stock` keeps the source recipe**
- **ACTION**: Copy `source_recipe` when a line is split.
- **IMPLEMENT**: one extra field in the `StockItem.objects.create(...)` of the split branch.
- **MIRROR**: `inventory/removal.py:119-130`.
- **VALIDATE**: test: splitting a prepared dish gives both parts the same recipe.

**Task 4: `consume_ingredient` (D7, D8)**
- **ACTION**: New rule in `inventory/consume.py`.
- **IMPLEMENT**: `consume_ingredient(*, actor, household, ingredient, amount, accepted_default=None) -> Consumed(taken: Decimal, missing: Decimal)`. Lock the household's lines of that ingredient ordered by `expiry_date` (undated last) then `id`; subtract line by line; delete lines that reach zero; log one `USED` event per line touched; clamp at what exists (D8); `amount <= 0` raises `InvalidQuantityError`; always-available ingredients take nothing and report nothing missing.
- **MIRROR**: `use_stock` (events, deletes at zero), `locked_item` (locking).
- **IMPORTS**: `from inventory.services import check_access, log_event, unit_of`; `from inventory.errors import InvalidQuantityError`.
- **GOTCHA**: `select_for_update(of=("self",))` with `order_by` and `select_related`; lock all candidate lines in one query, in a stable order, to avoid deadlocks between two cooks.
- **VALIDATE**: tests: takes from the earliest-expiring line first; spills to the next line; undated last; stops at zero and reports `missing`; other household's lines are never touched; level ingredients are refused here (they use `use_stock`).

**Task 5: `add_prepared`**
- **ACTION**: Create a prepared dish line from a recipe.
- **IMPLEMENT**: like `add_dish` (name, portions, location, expiry, `ensure_room_for_stock`, `KnownDish`?) but sets `source_recipe`, logs `PREPARED`, and does **not** add the name to the household's "bought dishes" list (it is not a bought dish).
- **MIRROR**: `inventory/services.py:184-224`.
- **VALIDATE**: tests: portions must be positive; place must be valid; cap respected.

**Checkpoint A commit.**

### Checkpoint B: the plan model and the coverage engine

**Task 6: `PlanEntry` model**
- **ACTION**: Model, constraints, migration.
- **IMPLEMENT**: fields `household`, `kind`, `recipe` (FK `SET_NULL`), `stock_item` (FK `SET_NULL`, for `stock` kind), `title` (snapshot, 120), `servings` (portions, small int, 1 to 100), `note` (200), `status` (`planned`, `done`), `done_at`, `created_by`, timestamps. Constraints: every kind needs a non-empty `title`; `servings` range; `done_at` is set exactly when `status` is `done`; index `(household, status, id)`. Meta ordering by `id` (the order items were added, which D6 uses).
- **MIRROR**: `recipes/models.py` constraints; `inventory/models.py` dish constraint.
- **GOTCHA**: do not add date fields: the plan is deliberately timeless (D2). `done_at` exists only to order and prune the "Recently done" list.
- **VALIDATE**: constraint tests insert bad shapes and expect `IntegrityError`.

**Task 7: `plans/pruning.py` (keep "Recently done" short)**
- **ACTION**: Bound the table (D4, D14).
- **IMPLEMENT**: `prune_done(household, keep=10)` deletes `done` items beyond the most recent `keep` (by `done_at`, then id); called inside the same transaction whenever an item is marked done. Never touches `planned` items.
- **VALIDATE**: unit and integration tests: the 11th done item removes the oldest; planned items survive; another household's items are never touched; pruning inside the cook transaction rolls back with it.

**Task 8: `recipes.queries.tool_status` extraction**
- **ACTION**: Move the owned-tool logic out of `recipe_detail`.
- **IMPLEMENT**: `tool_status(household, recipes) -> dict[recipe_id, tuple[ToolView, ...]]` in two queries; `recipe_detail` calls it for one recipe.
- **MIRROR**: `recipes/queries.py` tool block.
- **VALIDATE**: existing recipe tests stay green; a new test for several recipes at once asserts a constant query count.

**Task 9: `plans/coverage.py` (D6)**
- **ACTION**: The running balance.
- **IMPLEMENT**: `coverage(household, entries) -> dict[entry_id, Coverage(short: tuple[Shortage], missing_tools: tuple[str, ...])]`. Pure core `balance(requirements_in_order, stock_totals)` plus a loader: stock totals per ingredient (one query), recipe lines of the planned recipes (one or two queries), tool status via Task 8. Scaling uses `scale_amount(quantity, recipe.servings, entry.servings)` with no display rounding; `Shortage(label, missing_amount_text)` is worded with `format_quantity`.
- **GOTCHA**: only `planned` entries of kind `cook` and `prep` take part; `done` entries are ignored (their effect is already in stock); stock lines of dish kind never count; custom ingredients are keyed separately from catalog ones.
- **VALIDATE**: unit tests for the pure core (two meals sharing flour; exact fit; level out; always available; empty plan); integration test with a query-count ceiling.

**Checkpoint B commit.**

### Checkpoint C: planning rules

**Task 10: Entry services**
- **ACTION**: `create_entry`, `update_entry`, `delete_entry` in `plans/services.py`.
- **IMPLEMENT**: input dataclass `EntryInput(kind, recipe_name, servings, free_text, note, stock_item_id)`; the recipe is resolved by name with the Phase 3 resolver (either language, no accents) and must be visible to the household; the title snapshot is the recipe's display name or the free text; checks: portions, cap of 60 planned items per household, a `stock` entry must point to a dish line of this household. A `done` entry cannot be edited (so history is not rewritten): updating one raises `AlreadyDoneError`; it can still be deleted.
- **MIRROR**: `recipes/services.py` (`_validated_*`, limit errors, `IntegrityError` handling).
- **VALIDATE**: tests for every refusal, language-insensitive recipe lookup, isolation between households, permissions (`PermissionDeniedError` for outsiders).

**Task 11: `mark_done` and `eat_from_stock`**
- **ACTION**: Finish `bought` items; eat a prepared dish.
- **IMPLEMENT**: `mark_done(...)` sets status and time, no stock change (D12). `eat_from_stock(..., portions)` locks the entry, then calls `use_stock` on the chosen dish line (clamped to what is left, D8) and marks it done, all in one transaction.
- **GOTCHA**: double submit: lock the entry row first; the second call finds `done` and raises `AlreadyDoneError` (message: "This meal is already marked as done.").
- **VALIDATE**: tests including the double submit, a dish line that has gone, partial portions.

**Checkpoint C commit.**

### Checkpoint D: cooking

**Task 12: `cook_entry` (D7 to D10)**
- **ACTION**: One transaction that applies what the cook agreed.
- **IMPLEMENT**: `cook_entry(*, actor, household, entry, data: CookInput) -> CookResult`. `CookInput` holds `servings_cooked`, `ingredient_amounts` (per recipe line, `Decimal | None`), `level_steps` (set of line ids), `extra_lines` (stock line id and amount, up to 10), `stored` (up to 3: portions, location, expiry). Steps: lock the entry (must be `planned`, kind `cook` or `prep`, with a recipe); for each ingredient line with an amount call `consume_ingredient`, with `accepted_default=True` when the amount equals the pre-filled suggestion; for ticked level lines call `use_stock` on the first line of that ingredient; for extra lines call `use_stock`; for each stored row with portions call `add_prepared` (name from the recipe, `source_recipe`); mark done. Return what was taken, what was not in stock, and what was stored.
- **GOTCHA**: validate everything before changing anything where possible (amounts, places, portions) so a late error does not leave half the work; the transaction rolls back on any error anyway. The suggestion for each line comes from one function shared with the form (`cook_suggestion(entry)`), so "accepted default" is a real comparison.
- **VALIDATE**: tests: pre-filled amounts leave stock exactly reduced; 0 skips a line; clamped when stock is short and reported; extra line used; prep stores all portions in the fridge with expiry today plus keeps days; split across fridge and freezer; level box steps down once; second submit refused; cooking a recipe-less entry refused; another household's lines are refused (404-level error); everything rolled back on a failing stored row.

**Checkpoint D commit.**

### Checkpoint E: the plan page and adding items

**Task 13: Fifth tab**
- **ACTION**: Add Plan to the tab bar.
- **IMPLEMENT**: `_tabs.html` link with `active_tab == 'plan'`; CSS `repeat(5, ...)` on phones, `repeat(5, max-content)` on tablet; side menu unchanged.
- **GOTCHA**: five labels at 320 px in French ("Recettes", "Planning", "Outils", "Membres"): reduce padding and font on narrow screens as already done for four; the existing browser test asserts no clipped tab text.
- **VALIDATE**: update `tests/inventory/test_tabs.py` and `tests/e2e/test_layout.py` (add the plan page); run in French and English at 320.

**Task 14: Plan read model**
- **ACTION**: `plans/queries.py`.
- **IMPLEMENT**: `plan_view(household) -> PlanView(planned: tuple[ItemView, ...], recently_done: tuple[ItemView, ...])`; each `ItemView` has title, kind label, portions text, badges from `coverage` (short amounts, missing tools), `can_cook`, `can_eat`, `done`. Planned items are in the order added. Constant number of queries regardless of the number of items.
- **VALIDATE**: `django_assert_max_num_queries` with 0, 5 and 30 entries gives the same count.

**Task 15: Plan view and template**
- **ACTION**: `PlanView` at `h/<uuid>/plan/`.
- **IMPLEMENT**: one card per planned item with its badges (short amounts and missing tools, with a line saying what is short will be on the grocery list in the next phase), a collapsed "Recently done" section, an empty state with "Add to the plan" when nothing is planned. Phone: stacked cards; tablet and desktop: the `card-grid`. One filled button: "Add to the plan".
- **MIRROR**: `recipes/templates/recipes/list.html` and the page shape rules in `docs/design-direction.md` (no back link: it is a tab root).
- **VALIDATE**: view tests (members only, other household 404), page-shape test (no back link on the plan page, it is a tab root).

**Task 16: Add and edit entries**
- **ACTION**: `plans:add` (kind chooser, then the form for that kind), `plans:edit`, `plans:delete`.
- **IMPLEMENT**: forms per kind (recipe typed with `datalist`, portions default from the recipe, dish select for `stock`, free text for `bought`); errors keep the input; delete uses the shared confirm page; recipe page gets "Plan this" (links with the recipe name in the query).
- **MIRROR**: `recipes/forms.py`, `recipes/views.py` (`RecipeFormView`), `households/confirm.html`.
- **GOTCHA**: back link goes to the plan, labelled "Plan".
- **VALIDATE**: view and form tests; page-shape test extended for the new sub pages.

**Checkpoint E commit.**

### Checkpoint F: cook and eat pages

**Task 17: Cook form and page**
- **ACTION**: `plans:cook` for `cook` and `prep` entries.
- **IMPLEMENT**: pre-filled form from `cook_suggestion` (scaled lines with the amount in stock shown, level boxes, an "Other stock used" part, up to 3 "store" rows, default expiry from keeps days); portions cooked changes the suggestion on reload (`?servings=`, a plain GET like the recipe page, no script); one filled button "Save: cooked"; the success message lists what was taken, what was not in stock and what was stored; redirect to the plan.
- **GOTCHA**: on a phone the form is long: put "Other stock used" in a collapsed `details`; keep Enter submitting the main action (first submit button).
- **VALIDATE**: view tests (suggestions match the recipe, a short stock shows the note, errors keep input, double submit message), query-count ceiling on GET.

**Task 18: Eat and done pages**
- **ACTION**: `plans:eat` (portions, defaults to the entry's servings) and a POST-only `plans:done` for `bought` and `out`.
- **VALIDATE**: view tests; isolation; GET on POST-only pages is 405.

**Checkpoint F commit.**

### Checkpoint G: finishing

**Task 19: Stock and history display**
- **ACTION**: Show "from <recipe>" on prepared dishes; history lists "Prepared".
- **IMPLEMENT**: `select_related("source_recipe")` in `stock_for_household` (still one query); small text in `stock.html`.
- **VALIDATE**: existing stock query-count test stays one query.

**Task 20: Admin**
- **ACTION**: Read-only `PlanEntryAdmin` (superusers; no add or change), for support.
- **VALIDATE**: test it lists and cannot edit.

**Task 21: French strings and docs**
- **ACTION**: `makemessages`, fill the French catalog with the scratchpad helpers, `docs/development.md` section "Plans", `README.md` status line.
- **VALIDATE**: `compilemessages` clean; `missing.py` reports none.

**Task 22: Browser journey**
- **ACTION**: `tests/e2e/test_plan.py` at phone size.
- **IMPLEMENT**: add a recipe to the plan, see the shortfall and missing tool, add stock, mark it cooked, validate the pre-filled form, check stock lines and the prepared dish in the fridge; Enter saves; no sideways scroll at 320 px.
- **VALIDATE**: `uv run pytest -m e2e`.

**Task 23: Reviews and report (project rules)**
- **ACTION**: Run `code-reviewer`, `django-reviewer`, `security-reviewer`, then `a11y-architect` and the `click-path-audit` skill (new UI), then fix findings. Use `frontend-design-direction`, `design-system` and `make-interfaces-feel-better` for the new pages. Check 390, 320, 768 and 1280 px, light and dark, English and French.
- **IMPLEMENT**: write `.claude/PRPs/reports/kitchenhelper-meal-plan-report.md`, set PRD Phase 4 to complete, archive this plan to `plans/completed/`.

**Checkpoint G commit, push, open the PR (only when the requester asks).**

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| `prune_done` | 11 done items | the oldest is removed, planned items stay | yes |
| `balance` order | item A added before item B, both need the same flour, stock covers one | A covered, B short | yes |
| `balance` order | item A added before item B, both need the same flour, stock covers one | A covered, B short | yes |
| `plan` cap | the 61st planned item | `LimitReachedError` | yes |
| `balance` | two meals needing 300 g flour each, 400 g in stock | first covered, second short 200 g | yes |
| `balance` | water | never short | yes |
| `consume_ingredient` | lines expiring day 2, day 5, undated; amount spans two lines | earliest first, undated last | yes |
| `consume_ingredient` | more than exists | takes all, reports missing | yes |
| `cook_suggestion` | recipe for 4, cooked for 2 | amounts halved with 3-place rounding | yes |
| `cook_entry` | stock lower than the agreed amount | takes what exists, reports what was missing, never raises | yes |

### Integration and view tests
- Services: every refusal, permissions, isolation between households, double submit (cook, eat, done), rollback when a stored row is invalid, recipe deleted after planning (title kept, cook refused).
- Pages: members only (outsider 404), kept input on errors, French decimal comma in amounts, back links, one filled button per page, constant query counts on the plan and cook pages.
- Migrations: `makemigrations --check`; applying `inventory/0003` on existing data.

### Edge Cases Checklist
- [ ] Empty plan (empty state with a next action)
- [ ] 60 planned items, then one more
- [ ] Servings 0, 101, text
- [ ] 10 and 11 done items (pruning); an empty plan
- [ ] Two members cooking the same entry at once
- [ ] Recipe deleted or edited after planning (the plan uses the current recipe lines; the title stays)
- [ ] Stock line deleted between opening the cook form and saving
- [ ] Custom ingredient in a recipe (keyed separately)
- [ ] Level ingredient with no stock line
- [ ] Permission denied (outsider, other household's entry ids)

---

## Validation Commands

### Static Analysis
```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy .
```
EXPECT: zero errors (strict typing applies to `plans.*`).

### Unit Tests
```bash
uv run pytest tests/plans tests/inventory tests/recipes -q
```
EXPECT: all pass.

### Full Test Suite
```bash
./scripts/checks.sh
```
EXPECT: ruff, mypy, bandit, migrations check, compilemessages, tests with coverage of 80% or more.

### Database Validation
```bash
uv run python manage.py makemigrations --check --dry-run
```
EXPECT: no changes needed.

### Browser Validation
```bash
uv run pytest -m e2e -q
```
EXPECT: all journeys pass, including the layout test with the new page in English/light and French/dark at 320, 390, 768 and 1280 px.

### Manual Validation
- [ ] On the Preview server: plan a recipe, see the shortfall, add stock, cook, check the stock page and history.
- [ ] Open the plan on a phone and on a computer.

---

## Acceptance Criteria
- [ ] All tasks completed
- [ ] All validation commands pass
- [ ] Tests written first and passing
- [ ] No type or lint errors
- [ ] A household can list what it intends to cook and see per item whether inventory covers it and which tools are missing
- [ ] Confirming a cooked meal updates inventory with exactly the amounts the cook agreed to, and prepared portions appear in the fridge with the suggested expiry
- [ ] Pages follow `docs/design-direction.md`; accessibility and click-path audits run

## Completion Checklist
- [ ] Code follows the patterns above (services hold rules, views are thin)
- [ ] Errors are `DomainError` subclasses with user-safe messages
- [ ] Logging uses ids only
- [ ] No hardcoded values (limits and defaults are named constants)
- [ ] Every user-facing string is translated (EN and FR)
- [ ] Documentation updated
- [ ] No scope additions beyond "NOT Building"

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Five tabs do not fit at 320 px in French | M | M | Existing clipping test; smaller type and padding on narrow screens; fallback is moving Members into the header menu on phones |
| Running-balance shortfall surprises users because the added order decides who gets the stock | M | M | Show "short" with the missing amount, not a judgement; the page help text says items are served in the order added; reordering is a possible follow-up |
| Inventory and recipes now reference each other (FK by string) | L | M | One nullable FK, `SET_NULL`, migration order checked; no Python import from `inventory` to `recipes` |
| Cook form is long on a phone | H | M | Defaults accepted with one tap, "Other stock used" collapsed, one filled button, tested at 320 px |
| Clamping (D8) hides a stock error | M | L | The success message lists what was not in stock; history keeps every event |
| Concurrent cooking by two members | L | H | Entry row locked; second request gets `AlreadyDoneError`; ingredient lines locked in a stable order |
| Plan page grows slow with many items | L | M | Constant query count enforced by tests; cap of 60 planned items; done items pruned |

## Notes
- The PRD's open question on meal types is answered by D2 and D3 (no slots, no weeks; eating out dropped); "a ready meal bought in a shop goes on the grocery list" is honoured by D3 and D12. The PRD wording "weekly calendar" now reads "running plan".
- Flow agreed by the requester: the user plans; what is missing goes to the grocery list, updated live (Phase 5 reads the plan and `coverage`); once bought the user validates or edits the entries (Phase 5); once cooked the user validates or edits the cook form (this phase).
- Phase 5 will read `PlanEntry` (planned, cook and prep) and the same `coverage` rules to build the grocery list, so `coverage.py` returns structured shortages, not text.
- Phase 6 will use `StockItem.source_recipe` to find prepared portions of a recipe.
- Open for Phases 5 and 6 (not decided here): how a planned recipe declares what cooked ingredient it will produce so it can count as future stock. Likely a recipe field "makes N g of <ingredient>" (a link from recipe to ingredient, not between recipes). Phase 4 does not need it.
