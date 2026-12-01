# Plan: Grocery list (Phase 5)

## Summary
A new `groceries` app shows what the household has to buy: the shortfall of the plan (merged across plan items), level ingredients that are out, ready meals planned as "bought", and required tools the household does not own. The list is not stored: it is worked out from the plan and the stock every time it is shown, so it is always live. After shopping, one review page lists every line pre-filled (quantity, place, expiry from the catalog defaults); the user validates or edits it, and only then does stock change. The navigation becomes Stock, Recipes, Plan, Groceries, More, where "More" holds Tools and Members.

## User Story
As a member of a household, I want the app to tell me what to buy for what I plan, and to record my shopping with the quantities already filled in, so that I do not write lists and my inventory matches what I really bought.

## Problem → Solution
The plan shows what is short, but only per item and nowhere to act on it; shopping never reaches stock except one item at a time through "Add to stock" → one merged list built from the plan and stock, and one confirmation after the shopping trip that adds everything to stock, turns bought ready meals into dishes in stock, and records owned tools.

## Metadata
- **Complexity**: Large
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 5 - Grocery list
- **Estimated Files**: about 35 (about 12 app, 6 templates, 12 tests, plus edits to `households/`, `inventory/`, `plans/`, CSS, docs, French catalog)

---

## Decisions (D1 to D13)

| # | Decision | Alternatives rejected | Why |
|---|---|---|---|
| D1 | **The list is not stored.** It is derived from the plan and the stock on every request, so it is live by construction. The new `groceries` app has **no models and no migration** | A grocery table kept in sync by signals | Nothing can drift from reality; the plan's shortfall engine already exists. Cost: the list cannot hold manual notes (see D11) |
| D2 | Sections: **To buy** (ingredient shortfall merged across plan items, each line saying which items need it), **Running out** (level ingredients at "out" that are not already listed), **Ready meals** (plan items of kind bought), **Tools** (required tools missing for planned cook and prep items; optional tools are not listed, the PRD's proposal) | One flat list | Matches the PRD scope: merge duplicates, include bought meals, tools apart |
| D3 | The quantity to buy is the shortage. The **suggested purchase** is the smallest multiple of the catalog pack size that covers it, else the shortage rounded up to a whole unit; place and expiry come from the catalog defaults (`suggest_shopped`). Level ingredients are bought as "full". Whether the suggestion was accepted unchanged is recorded (`accepted_default`, the PRD success metric) | Buy exactly the shortage; always one pack | People buy packs, and the PRD says "quantity (a typical pack size)" |
| D4 | **One review page after shopping** ("Record shopping"): every line pre-filled and ticked; the user unticks what was not bought and edits quantity, place and expiry; saving applies everything in one transaction (all or nothing). Unticked lines stay on the list. A partial purchase simply leaves a smaller shortfall | One confirmation per item; tick while in the shop | The PRD wants the user to validate or edit what was bought; one trip, one confirmation. Ticking in the shop is offline-list work (Phase 7) |
| D5 | Buying a **level** ingredient updates its existing "out" line to full (new place and expiry) instead of adding a second line next to a stale "out" line | Always add a new line | The Phase 2 rule keeps level lines at "out" precisely so Phase 5 can renew them |
| D6 | Buying a **ready meal** creates a prepared dish (portions, place, expiry) and turns the plan item into an "eat from stock" item pointing at that dish, so it can later be marked "Eaten" | Mark the plan item done on purchase; leave it as a bought item | The PRD: a ready meal bought joins inventory as a prepared meal; eating it then follows the normal rule |
| D7 | Buying a **tool** marks it owned (catalog tool through the existing tool list rule, custom tool by name) | A separate tool wishlist | Reuses `inventory.tools` |
| D8 | **Stale protection:** the review form carries a signature of the lines it was built from (as the cook form does); if the plan or stock changed meanwhile, the page reopens fresh with a message instead of applying old lines | Apply whatever was posted | Same defect the cook form had; cheap to prevent |
| D9 | Always-available ingredients (water) never appear (the shortfall engine already skips them). The list matches needs against **stock only**: counting planned cooked output as future stock needs a way for a recipe to declare what it produces, which is open and left to Phase 6 | Guess the output by name | Requester decision: no links between recipes; the matching comes later |
| D10 | **Navigation (requester decision, option A):** the bar is Stock, Recipes, Plan, Groceries, More. "More" opens a page listing Tools and Members. Those two pages become sub pages of More: a back link "‹ More" and the More tab shown as current. Five tabs, so the tab-fit test (320 px, English and French) still applies; if "Groceries" clips, the fallback label is "Shopping" | A drawer; merging Tools into Stock | The sixth tab does not fit on a phone |
| D11 | Not stored means no manual items: a grocery line the plan does not need cannot be added by hand in this phase (the PRD scope is "generated from the plan minus stock") | Free-text items | YAGNI; can be added later with a small model |
| D12 | The plan page's "(coming soon)" note becomes a link to the grocery list | Leave the note | The loop plan, shop, cook is now complete |
| D13 | Limits: at most 100 lines on the review page (a plan holds 60 items, so this cannot be reached; the service still refuses more), amounts 10 digits with 3 decimals | None | Same style as the other forms |

## UX Design

### Before
```
┌────────────────────────────────────────┐
│ Tabs: Stock | Recipes | Plan | Tools | Members │
│ Plan: "Short: Milk 1 l"  (per item)     │
│ Shopping: Stock > Add to stock, one     │
│ item at a time, searching each name     │
└────────────────────────────────────────┘
```

### After
```
Phone (390 px)                          Review after shopping
┌──────────────────────────┐          ‹ Groceries
│ Groceries                │          Record shopping
│ [ I went shopping ]      │          Check what you bought. Nothing changes in
│                          │          your stock until you save.
│ To buy                   │          ┌ Milk ──────────────────────────┐
│ ┌ Milk · 1 l ──────────┐ │          │ [x] bought                     │
│ │ for Pancakes, Flan   │ │          │ Amount [ 1000 ] ml             │
│ └──────────────────────┘ │          │ Where [Fridge ▾] Expires [date]│
│ ┌ Wheat flour · 150 g ─┐ │          └────────────────────────────────┘
│ │ for Pancakes         │ │          ┌ Salt (a bit left → full) ──────┐
│ └──────────────────────┘ │          │ [x] bought   Where [Pantry ▾]  │
│ Running out              │          └────────────────────────────────┘
│  Salt                    │          ┌ Lasagne (ready meal) ──────────┐
│ Ready meals              │          │ [x] bought  Portions [ 2 ]     │
│  Lasagne · 2 portions    │          │ Where [Fridge ▾] Expires [   ] │
│ Tools                    │          └────────────────────────────────┘
│  Pan (for Pancakes)      │          ┌ Pan ───────────────────────────┐
│                          │          │ [x] I own it now               │
│ Stock | Recipes | Plan | │          └────────────────────────────────┘
│ Groceries | More         │          [ Save shopping ]  Cancel
└──────────────────────────┘
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Tab bar | Stock, Recipes, Plan, Tools, Members | Stock, Recipes, Plan, Groceries, More | Tools and Members move under More |
| Tools and Members pages | Tabs | Sub pages of More with a back link | Back link `‹ More` per the page shape rule |
| Plan page | "grocery list (coming soon)" | Link to the grocery list | |
| Shopping | One item at a time | One review page, pre-filled | Defaults accepted are logged |
| Ready meal in the plan | "Done" only | After buying: "Eaten" from stock | Plan item becomes an eat-from-stock item |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `plans/coverage.py` | all | `coverage()`: per-item shortages with ingredient references; `stock_of`, `stock_key` |
| P0 | `inventory/defaults.py` | 96-135 | `suggest_shopped`, `Suggestion`, `is_default` |
| P0 | `inventory/services.py` | 158-196 | `add_stock` (records `accepted_default`), `edit_stock`, `add_dish`, `check_access` |
| P0 | `plans/cook_forms.py`, `plans/cook_views.py` | all | The pre-filled form with a signature, recalculation, all-or-nothing posting: mirror for the review page |
| P1 | `plans/cooking.py` | 60-130, 280-370 | Suggestion dataclasses, one-transaction application, result lines |
| P1 | `inventory/tools.py` | 28-100 | `set_tool_owned`, `add_custom_tool`, `tools_for_household` |
| P1 | `recipes/queries.py` | `tool_status` | Tool ownership for several recipes in two queries |
| P1 | `plans/services.py`, `plans/models.py` | all | `PlanEntry` kinds and the constraint tying kinds to references (D6 changes kind) |
| P1 | `households/views.py`, `households/templates/households/` | all | Members page and the tab include |
| P2 | `tests/plans/test_cook_views.py`, `tests/plans/test_coverage.py`, `tests/e2e/test_plan.py`, `tests/e2e/test_layout.py` | all | Test shapes to copy |
| P2 | `docs/design-direction.md` | all | Page shape (back link, one filled button, cards) |

## External Documentation
No external research needed: the feature uses established internal patterns (derived read models, services, pre-filled forms).

---

## Patterns to Mirror

### NAMING_CONVENTION
// SOURCE: `plans/` layout
Files per concern: `queries.py` (read models), `services.py` (rules), `forms.py`, `views.py`, `urls.py`, `errors.py`, `templates/<app>/`. Service functions are keyword-only and start with `check_access`.

### SERVICE_PATTERN
// SOURCE: `inventory/services.py:158-195`
```python
@transaction.atomic
def add_stock(*, actor, household, ingredient, amount, level, location, expiry_date, accepted_default=False) -> StockItem:
    check_access(actor=actor, household=household)
    ...
    log_event(..., kind=EventKind.SHOPPED, accepted_default=accepted_default)
```
`record_shopping` calls these functions (it does not write stock itself) inside one transaction.

### FORM_WITH_SIGNATURE
// SOURCE: `plans/cook_forms.py` (`signature_of`, hidden `lines`), `plans/cook_views.py` (`post`)
The form is built from the current list; a hidden signature of the line keys is compared on post; a mismatch reopens the page with a warning.

### ERROR_HANDLING
// SOURCE: `plans/errors.py`
```python
class PlanError(DomainError): ...
class AlreadyDoneError(PlanError): ...
```
New: `groceries/errors.py` with `GroceryError(DomainError)`, `InvalidShoppingError`, `StaleListError`.

### LOGGING_PATTERN
// SOURCE: `plans/cooking.py` (end of `cook_entry`)
```python
logger.info("item cooked", extra={"household_id": str(household.pk), "entry_id": current.pk})
```
Ids only. Note: the console format prints only the message, so put the useful words in the message text.

### TEST_STRUCTURE
// SOURCE: `tests/plans/test_cook_views.py`
Shared fixtures in `tests/conftest.py`; helpers in `tests/helpers.py` (`app_urls("groceries")`); `client.force_login`; query-count ceilings; a French cookie test for decimal commas.

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `groceries/__init__.py`, `apps.py`, `errors.py` | CREATE | New app, no models |
| `groceries/queries.py` | CREATE | `grocery_list(household)` read model, `suggest_purchase` (pure) |
| `groceries/services.py` | CREATE | `record_shopping` |
| `groceries/forms.py` | CREATE | The review form with a signature |
| `groceries/views.py`, `groceries/urls.py` | CREATE | List page and review page |
| `groceries/templates/groceries/list.html`, `shop.html` | CREATE | The two pages |
| `households/views.py`, `households/urls.py` (or the app urls) | UPDATE | `MoreView`; Members is a sub page |
| `households/templates/households/more.html` | CREATE | List of Tools and Members |
| `households/templates/households/_tabs.html` | UPDATE | Five tabs: Stock, Recipes, Plan, Groceries, More |
| `households/templates/households/detail.html`, `inventory/templates/inventory/tools.html` | UPDATE | Back link `‹ More`; active tab More |
| `inventory/tool_views.py` | UPDATE | `active_tab = "more"` |
| `plans/templates/plans/plan.html` | UPDATE | Link to the grocery list instead of "coming soon" |
| `plans/coverage.py` | UPDATE | Expose what the grocery list needs (tool references with their keys) |
| `kitchenhelper/settings.py`, `kitchenhelper/urls.py`, `pyproject.toml`, `tests/test_runtime_imports.py` | UPDATE | Register the app (coverage source, strict typing list, image packages) |
| `core/static/core/app.css` | UPDATE | Grocery and review styles; five-tab fit |
| `tests/groceries/*`, updates to `tests/inventory/test_tabs.py`, `tests/core/test_page_shape.py`, `tests/e2e/*` | CREATE / UPDATE | Tests first |
| `locale/fr/LC_MESSAGES/django.po`, `docs/development.md`, `docs/design-direction.md`, `README.md` | UPDATE | French, conventions, navigation, status |

## NOT Building
- Manual grocery items, notes, quantities typed in by hand that the plan does not need (D11).
- Counting planned cooked output as future stock (D9: Phase 6).
- Optional tools on the list, "running low" thresholds for amount ingredients, per-store or per-aisle grouping, prices, shopping history.
- Ticking items in the shop, offline use, sharing the list (Phase 7).
- Suggestions of what to cook from what expires (Phase 6).
- The recipe workbook import and export (still the Phase 3 follow-up).

---

## Step-by-Step Tasks

Tests first (red), then code (green), for every task. Each checkpoint ends with `./scripts/checks.sh` green and a commit.

### Checkpoint A: navigation

**Task 1: More page and tab bar**
- **ACTION**: Replace the Tools and Members tabs with Groceries and More; add the More page.
- **IMPLEMENT**: `MoreView` at `h/<uuid>/more/` (`households:more`) listing Tools and Members as cards; `_tabs.html` links Stock, Recipes, Plan, Groceries, More (`groceries:list` is added in Checkpoint B: until then the Groceries link is added together with the app); Tools and Members templates extend the household base with `active_tab = "more"` and a back link `‹ More`.
- **MIRROR**: `core/_crumb.html` and the page shape rules in `docs/design-direction.md`.
- **GOTCHA**: five labels at 320 px in French ("Courses" for Groceries, "Plus" for More); the layout test asserts no clipped tab text. Fallback label "Shopping" if "Groceries" clips.
- **VALIDATE**: update `tests/inventory/test_tabs.py` (Tools and Members now show More as current), `tests/core/test_page_shape.py` (they have a back link to More; More is a tab root), `tests/e2e/*` links; run the layout test in both languages.

**Checkpoint A commit.**

### Checkpoint B: the list

**Task 2: App skeleton**
- **ACTION**: Create `groceries` and register it.
- **IMPLEMENT**: `apps.py`; settings, urls, coverage source, strict mypy list, image packages test.
- **VALIDATE**: `uv run python manage.py check`.

**Task 3: `suggest_purchase` (pure)**
- **ACTION**: The suggested purchase for one ingredient and a shortage (D3).
- **IMPLEMENT**: `suggest_purchase(measure_type, missing, default_location, default_shelf_life_days, default_pack_size, today) -> Suggestion`: level, full; pack size known, the smallest multiple covering `missing`; else `missing` rounded up to a whole unit; place and expiry as `suggest_shopped`.
- **MIRROR**: `inventory/defaults.suggest_shopped` (reuse it for place and expiry).
- **VALIDATE**: unit tests: 150 g with a 1000 g pack gives 1000; 1200 g gives 2000; no pack size gives 150; a count of 2.5 gives 3; level gives full; shelf life gives the expiry.

**Task 4: `grocery_list(household)`**
- **ACTION**: The read model.
- **IMPLEMENT**: planned cook and prep items with `coverage.coverage` → merge shortages by `stock_key`, summing amounts and naming the items (`needed_for`); level shortages once; "Running out": stock lines at level out whose ingredient is not already listed; ready meals from planned bought items; tools: required and not owned, unique by key or normalised custom name, with `needed_for`; each ingredient line carries its `Suggestion`. Returns `GroceryList(ingredients, running_out, meals, tools)` and a `signature`.
- **MIRROR**: `plans/queries.py` and `plans/coverage.py` (fixed number of queries).
- **GOTCHA**: sum the shortages, not the needs, so partially covered items are not double counted; custom ingredients keep their own key; done items are not listed.
- **VALIDATE**: tests: two items sharing flour merge into one line; a shortage already covered by a stock lot disappears; a level out appears once even if two items need it; water never appears; a done item adds nothing; a deleted recipe adds nothing; another household's stock does not count; a constant number of queries with 12 items.

**Task 5: The list page**
- **ACTION**: `GroceriesView` at `h/<uuid>/groceries/` (`groceries:list`), a tab root.
- **IMPLEMENT**: sections as cards; one filled button "I went shopping" when there is anything to buy; an empty state "Nothing to buy" with a link to the plan; no back link.
- **MIRROR**: `plans/templates/plans/plan.html`.
- **VALIDATE**: view tests (members only, 404 for others, sections, empty state), page-shape test.

**Checkpoint B commit.**

### Checkpoint C: recording shopping

**Task 6: Errors and the shopping input**
- **IMPLEMENT**: `groceries/errors.py`; input dataclasses `BoughtIngredient(key, amount, location, expiry_date)`, `BoughtMeal(entry_id, portions, location, expiry_date)`, `ShoppingInput(ingredients, meals, tools)` with read-only containers.
- **VALIDATE**: covered by Task 7.

**Task 7: `record_shopping`**
- **ACTION**: One transaction that applies the reviewed list.
- **IMPLEMENT**: resolve each key (`i:<id>` catalog, `c:<id>` custom ingredient of this household) or refuse; amount lines: `add_stock` with `accepted_default` computed against the suggestion for the line as it is now; level lines: update the ingredient's "out" line to full via `edit_stock`, else `add_stock` full; ready meals: lock the entry (must be a planned bought item of this household), `add_dish`, then set the entry to kind stock pointing at the new dish (D6); tools: `set_tool_owned` for a catalog key, `add_custom_tool` for a custom name; return what was added, per line.
- **MIRROR**: `plans/cooking.cook_entry` (lock first, validate before applying, one transaction, result lines).
- **GOTCHA**: lock the plan entries and the ingredient stock lines in one fixed order (by id) as `cook_entry` does; refuse more than 100 lines; a stock-full error rolls everything back.
- **VALIDATE**: tests: amount purchase adds a lot with the right place and expiry and logs `accepted_default` true only when unchanged; a level out line becomes full and no second line appears; a ready meal becomes a dish and the plan item an "eat from stock" item that can then be eaten; a catalog tool becomes owned; a custom tool is added; an unknown key, another household's custom ingredient, a bought entry that is already done or is another household's are refused and change nothing; all or nothing on a failing line; outsiders refused; double submit changes nothing the second time.

**Checkpoint C commit.**

### Checkpoint D: the review page

**Task 8: Review form**
- **ACTION**: `ShoppingForm` built from the list.
- **IMPLEMENT**: per ingredient line a tick, an amount (not for levels), a place and an expiry; per meal a tick, portions, place, expiry; per tool a tick; hidden `lines` signature; localised decimals; `to_input()` ignores unticked lines; a ticked amount line without an amount is an error.
- **MIRROR**: `plans/cook_forms.py`.
- **VALIDATE**: form tests including the French decimal comma and an error summary.

**Task 9: Review view and template**
- **ACTION**: `ShopView` at `h/<uuid>/groceries/shop/` (`groceries:shop`), a sub page of Groceries with a back link.
- **IMPLEMENT**: GET shows the pre-filled form; POST checks the signature (stale: redirect with a warning), validates, calls `record_shopping`, then redirects to the list with a message naming what was added; errors keep the typed input and open nothing hidden; one filled button "Save shopping".
- **MIRROR**: `plans/cook_views.CookView`.
- **GOTCHA**: errors inside collapsed sections are opened (the lesson from the cook form); Enter in a field submits the main action; a constant number of queries.
- **VALIDATE**: view tests for each path above, the stale list, isolation, French comma, query count.

**Checkpoint D commit.**

### Checkpoint E: joining it up and finishing

**Task 10: Plan page link and tool references**
- **ACTION**: Replace "(coming soon)" with a link; make coverage hand over tool keys.
- **VALIDATE**: plan page test; tool list stays correct.

**Task 11: French, docs, browser journey**
- **ACTION**: French strings; `docs/development.md` section "Groceries", `docs/design-direction.md` navigation text, README status; `tests/e2e/test_groceries.py`: plan a recipe, see the list, shop with Enter, check stock, see the list empty, cook; layout test gains the new pages; five-tab fit in French.

**Task 12: Reviews and report (project rules)**
- **ACTION**: `code-reviewer`, `django-reviewer`, `security-reviewer`, `a11y-architect`, `click-path-audit`, `silent-failure-hunter`; use `frontend-design-direction`, `design-system`, `make-interfaces-feel-better`; check 390, 320, 768 and 1280 px, light and dark, English and French. Write the report, set PRD Phase 5 complete, archive this plan.

**Checkpoint E commit, push, open the PR only when asked.**

---

## Testing Strategy

### Unit Tests
| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| `suggest_purchase` | 150 g, pack 1000 g | 1000 | yes |
| `suggest_purchase` | 1200 g, pack 1000 g | 2000 | yes |
| `suggest_purchase` | 2.5 items, no pack | 3 | yes |
| merge | two items short of the same flour | one line, summed, both titles | yes |
| signature | list changes between GET and POST | stale, nothing applied | yes |

### Integration and view tests
- Services: every refusal, all or nothing, isolation, permissions, double submit, accepted-default logging.
- Pages: members only, kept input, French decimals, back links, one filled button, constant queries.
- Navigation: tabs, More page, sub pages show More as current, tab text fits at 320 px in both languages.

### Edge Cases Checklist
- [ ] Empty plan and empty stock; a plan fully covered
- [ ] The same ingredient short for several items; a custom ingredient
- [ ] A level ingredient out in stock and also needed by the plan
- [ ] A ready meal bought, then eaten; a ready meal item already done
- [ ] A tool needed by two items; a custom tool
- [ ] Stock full when saving; a plan item removed between GET and POST
- [ ] Permission denied; another household's keys and entry ids

---

## Validation Commands

### Static Analysis
```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy .
```
EXPECT: zero errors (strict typing on `groceries.*`).

### Unit Tests
```bash
uv run pytest tests/groceries tests/plans tests/inventory -q
```
EXPECT: all pass.

### Full Test Suite
```bash
./scripts/checks.sh
```
EXPECT: ruff, mypy, bandit, migrations check (no new migration), compilemessages, tests with coverage of 80% or more.

### Browser Validation
```bash
uv run pytest -m e2e -q
```
EXPECT: all journeys pass, including the layout test with the new pages in English/light and French/dark at 320, 390, 768 and 1280 px.

### Manual Validation
- [ ] On the Preview server: plan a recipe, open Groceries, record shopping, see the stock, cook.
- [ ] Try it on a phone and on a computer.

---

## Acceptance Criteria
- [ ] All tasks completed
- [ ] All validation commands pass
- [ ] Tests written first and passing
- [ ] The list always matches the plan and stock, with no stored copy
- [ ] Recording shopping adds exactly what the user confirmed, with defaults pre-filled and logged
- [ ] Navigation is Stock, Recipes, Plan, Groceries, More, and fits at 320 px in both languages
- [ ] Accessibility and click-path audits run and findings fixed

## Completion Checklist
- [ ] Code follows the patterns above (services hold rules, views are thin)
- [ ] Errors are `DomainError` subclasses with user-safe messages
- [ ] Logging uses ids and puts the useful words in the message
- [ ] Every user-facing string is translated (EN and FR) and a test enforces it
- [ ] Documentation updated
- [ ] No scope additions beyond "NOT Building"

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| "Groceries" clips at 320 px | M | L | Tab-fit test; fallback label "Shopping" |
| The list changes while the user shops | M | M | Signature check; reopen fresh with a message |
| A purchase suggestion the user finds wrong (pack multiples) | M | L | Always editable; accepted-default metric shows how often it is right |
| Converting a plan item after buying a ready meal surprises users | L | M | The message says it; the item shows as eat from stock |
| Level update replaces an "out" line (history) | L | L | `edit_stock` logs the change |
| Review page long on a phone | M | M | Everything pre-ticked and pre-filled, one filled button, tested at 320 px |
| Two members record shopping at once | L | M | Entries and stock lines locked in one order; second post sees a changed list |

## Notes
- The shortfall used here is `plans.coverage`; the grocery list only merges and presents it, so the rules stay in one place.
- Open for Phase 6: how a planned recipe declares the cooked ingredient it produces, so planned output counts as future stock; then the list stops asking to buy what the plan will cook.
- The console log prints only the message, not the extra fields; put the useful words in log messages.
