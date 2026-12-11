# Implementation Report: Meal plan (Phase 4)

## Summary
A new `plans` app gives each household one running plan: what it intends to cook and for how many portions, with no weeks, days, times or slots. A planned item is a cook, a meal prep session, a prepared dish to eat from stock, or a bought meal. Each cook or prep item shows what stock does not cover (a running balance in the order items were added, kept as structured data for the grocery list) and which required tools are missing. "Cooked" opens a pre-filled, editable confirmation (recipe amounts scaled to the portions, what stock holds, other stock lines used, level steps, prepared portions to store with an expiry, splittable between places); stock changes only when the cook saves, all or nothing. Short stock never blocks. A fifth tab, Plan, joins the bar.

## Assessment vs Reality

| Metric | Predicted (Plan) | Actual |
|---|---|---|
| Complexity | Large | Large |
| Confidence | 7/10 | 7/10: reviews found real defects in the cook form and cooking rules, none structural |
| Files | about 45 | 56 files changed, about 6,000 lines added, 1,176 tests in total |

## Tasks Completed

| Checkpoint | Content | Status |
|---|---|---|
| A | Take an ingredient across stock lines (earliest expiry first), store prepared dishes, `source_recipe` on stock lines | Done |
| B | `PlanEntry` model, pruning of the done list, shortfall engine, shared tool status | Done |
| C | Planning rules: add, change, remove, mark done, eat from stock | Done |
| D | Cooking: pre-filled suggestion and one-transaction confirmation | Done |
| E | Plan page, add, edit and remove, fifth tab, "Plan this" on recipes | Done |
| F | Cook and eat pages | Done |
| G | Stock shows the source recipe, read-only admin, French, docs, browser journey, reviews | Done |

## Decisions that changed during the build
- No weeks, days, times, slots or recurrence (requester): one running plan.
- Cooking never blocks when stock is short (requester); grocery list fed by the shortfall (Phase 5).
- Cooked things are ordinary ingredients, no links between recipes (requester); matching planned cooked output against needs is left to Phases 5 and 6.
- Eating out was dropped as a kind.
- Tab restructuring is left to Phase 5 (requester).

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static analysis | Pass | ruff, format, mypy (strict on `plans`), bandit |
| Tests | Pass | 1,176 tests, 96.7% coverage |
| Browser (Chromium) | Pass | 6 journeys: the plan journey (plan, shortfall, edit-and-Enter cooking, meal prep into the fridge) and the layout test across 320, 390, 768 and 1280 px, English/light and French/dark, including the cook and add pages and tab text fit |
| Migrations | Pass | `makemigrations --check` clean; `inventory/0003` depends on `recipes/0001` with no cycle |
| Real Docker image, PostgreSQL, real phone | Not verified | Not available here |

## Reviews
Five reviews (code quality, Django, security, accessibility, click-path). Fixed:
- The cook form was two forms: changing "Portions cooked" did not affect what was saved, and "Update amounts" threw away everything typed. It is now one form that recalculates when the portions change and keeps the rest.
- A recipe edited while the form was open made the cook silently take nothing; a signature of the recipe lines now catches it.
- A level step-down could skip a line that still had stock, and ordered undated lines first; an "out" level line chosen under "other stock" aborted the whole cook.
- Two members cooking at once could deadlock on PostgreSQL; stock lines are now locked in one order.
- A recipe name shared by the catalog and a household resolved differently per database; the household's wins.
- Double submit gave a bare 404; it is now "This item is already done." The 60-item cap is checked under a lock on the household row.
- Errors hidden inside closed sections now open them, with a summary; disclosure chevrons; rows told apart for screen readers; plan cards have headings and buttons that name their item; static notices are no longer live regions.
- A planned dish that left stock is explained; the stock select needs an explicit choice; the add form names the kind chosen; "Plan this" carries the viewed portions.
- The database ties each kind to its references (cook and prep have a recipe field only, stock has a stock line only).

Not changed, on purpose:
- Field errors are rendered inside labels across the whole app, without `aria-describedby`; fixing it is a project-wide form change (also in `docs/design-direction.md`).
- Messages put `role="status"` on each list item; a single live region is a project-wide change.
- Cancel and the back link on the add form go to the plan, not to the recipe or the chooser the user came from.
- Deleting a done item from "Recently done" is allowed (it clears history and changes no stock).
- `PlanEntry` writes from the admin or a shell are not blocked beyond the constraints (the admin is read-only).

## Deviations from Plan
- The plan listed a "Recently done" cap enforced by pruning when an item is finished; it is as designed.
- "Update amounts" is no longer a separate button: changing the portions and pressing Enter or "Mark as cooked" recalculates once (with a message), so Enter never cooks with stale amounts.

## Next Steps
- [ ] Merge, run Preview cleanup once, then Preview on `main`; try the plan and cooking on a phone.
- [ ] Phase 5: grocery list, built from `plans.coverage` (structured shortages), with "once bought, validate or edit". It will also have to rethink the tab bar.
- [ ] Open for Phases 5 and 6: how a planned recipe declares the cooked ingredient it will produce, so it can count as future stock.
