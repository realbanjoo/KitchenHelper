# Plan: Food to buy offsets shortages (food model F4)

## Summary
A plan item "buy 1 l of milk" is food that will be in stock. Today it is added to the grocery list
*on top of* what a recipe still lacks, so a recipe that needs 500 ml of milk plus a buy item of
1 l asks for 1.5 l. After this change the planned purchase covers the recipe first: the recipe is
shown as covered "by the plan", and the grocery list asks for 1 l. Also tighten
`PlanEntry.food` from `CASCADE` to `RESTRICT`, like every other food reference.

## User Story
As a household member, I want food I plan to buy to count as food I will have, so that my recipes
are not reported as short and my grocery list does not ask for the same food twice.

## Problem → Solution
Buy items are in the grocery list but invisible to the plan walk (`plans/coverage.py`), so cook
items still report a shortage and the list adds both. → Planned buy items join the pool of planned
food (like planned meal prep output), after stock, in any plan order.

## Metadata
- **Complexity**: Small to Medium (about 8 files, no new table)
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`, Phase 6 follow-up (food model F4)
- **Estimated Files**: 8, one migration (state only)

---

## UX Design

### Before
```
Plan:   Crepes (needs 500 ml milk)     "Short: Milk 500 ml"
        Buy Milk 1 l
Groceries: Milk 1.5 l   (needed for Crepes, Buy Milk)
```

### After
```
Plan:   Crepes (needs 500 ml milk)     "Covered by the plan: Milk 500 ml (Buy Milk)"
        Buy Milk 1 l
Groceries: Milk 1 l     (needed for Buy Milk, Crepes)
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Plan item shortage | counts buy items as nothing | planned purchase covers it | shown in the existing "from the plan" line |
| Grocery list line | buy quantity + recipe shortage | buy quantity + only what the purchase does not cover | `needed_for` still lists both items |
| Use soon / suggestions | ignore planned purchases | count them in the planned pool | same pool, one rule |
| Deleting a food | silently removes plan items buying it | refused while a plan item buys it | admin shows the usual "cannot delete" |

---

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `plans/coverage.py` (`Output`, `_Slot`, `walk`, `planned_outputs`, `coverage`) | The pool of planned food and the walk; the change is in `planned_outputs` |
| P0 | `groceries/queries.py` (`_merge_shortages`, `grocery_list`) | Buy lines plus recipe shortages are merged here |
| P0 | `groceries/services.py` (`_finish_buy_items`, `record_shopping`) | Purchases finish buy items first; unchanged but must be re-tested |
| P1 | `suggestions/queries.py` (`_ideas`, `planned_outputs` use) | Reads the same pool |
| P1 | `plans/templates/plans/_item.html` and `plans/queries.py` (`ItemView.from_plan`) | Wording of the "from the plan" line |
| P1 | `plans/models.py` (`PlanEntry.food`) | `CASCADE` to `RESTRICT` |
| P2 | `tests/plans/test_coverage.py`, `tests/groceries/test_queries.py`, `tests/helpers.py` (`buy_food`, `buy_entry`) | Test patterns and helpers |

## Patterns to Mirror
- Meal prep outputs are `Output(producer, key, amount, title)` objects in `planned_outputs`; a planned buy item becomes one with `producer=entry.pk`, `key=stock_key(entry.food_id)`, `amount=entry.quantity`, `title=entry.title`.
- `walk` already takes stock first, then the pool, never an item's own output, any plan order.
- Level foods and always-available foods are never bought (skipped in `_merge_shortages`): skip them here too.
- Rules stay in `plans/` and `groceries/` read models; tests first, `tests/helpers.py` builders.

## Files to Change
| File | Action | Justification |
|---|---|---|
| `plans/coverage.py` | UPDATE | `planned_outputs` includes planned BUY entries |
| `plans/models.py`, `plans/migrations/0004_buy_food_restrict.py` | UPDATE/CREATE | `food` on_delete RESTRICT (state-only) |
| `plans/queries.py`, `plans/templates/plans/_item.html` | UPDATE | Wording: "Covered by the plan" for food to buy as well as food made |
| `groceries/queries.py` | UPDATE (only if the merge double counts) | Verify line = buy quantity + remaining shortage |
| `suggestions/queries.py` | VERIFY | Shares the pool |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | New wording |
| `tests/plans/test_coverage.py`, `tests/groceries/test_queries.py`, `tests/plans/test_models.py`, `tests/e2e/test_food_plan.py` | UPDATE | Offsets, RESTRICT, journey |
| `docs/development.md` | UPDATE | One line on the pool |

## NOT Building
- Netting by quantity across different foods or units (same food id only).
- Reserving the purchase for one recipe: it is a projection, like stock.
- Changing how a purchase is recorded (`record_shopping` already finishes buy items first).

## Step-by-Step Tasks
### Task 1: Failing tests
- **IMPLEMENT**: in `test_coverage.py`: recipe needing 500 ml milk, no stock, buy item 1 l → no shortage and `from_plan` names the buy item; buy item 300 ml → shortage 200 ml; buy item before or after the recipe in the plan gives the same result; the buy item does not cover itself; two recipes share one purchase (first takes it, second short); level and always-available foods ignored. In `test_queries.py`: grocery line quantity is 1 l (not 1.5 l) with needed_for both; a recipe needing 1.5 l with a 1 l purchase lists 1.5 l. In `test_models.py`: deleting a food that a plan item buys raises `ProtectedError`/`RestrictedError`; deleting a household still works.
- **VALIDATE**: tests fail for the right reason.

### Task 2: `planned_outputs` includes buy items
- **ACTION**: return outputs for `Kind.BUY` planned entries with a food and quantity (food not level, not always-available; needs `select_related("food")` already used by callers).
- **GOTCHA**: callers pass entries loaded with `recipe` only: check `plans/views.py`/`plans/queries.py` and `suggestions/queries.py` load `food` (add `select_related("food")`), and keep the fixed query count tests green.
- **VALIDATE**: Task 1 tests pass.

### Task 3: Wording and display
- **ACTION**: the "from the plan" line says where food comes from ("Buy Milk" or the meal prep title); make the sentence neutral: "Covered by the plan: …".
- **VALIDATE**: plan page test and French strings.

### Task 4: RESTRICT migration
- **ACTION**: `on_delete=models.RESTRICT`; `makemigrations`.
- **GOTCHA**: Django enforces `on_delete` in Python, so the migration has no SQL on PostgreSQL. A household delete still works because its plan items go with it in the same cascade.

### Task 5: E2E and docs
- **ACTION**: extend `tests/e2e/test_food_plan.py` with the offset journey; document the rule.

## Testing Strategy
See Task 1. Edge cases: buy quantity larger than needed (surplus unused), partial purchase lowering a buy item then re-walking, buy item for a food no recipe uses, many items (query count unchanged).

## Validation Commands
```bash
export KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh
./scripts/checks.sh && uv run pytest -m e2e tests/e2e/test_food_plan.py -q
```

## Acceptance Criteria
- [ ] A recipe covered by a planned purchase is not short; the grocery list does not double count
- [ ] A food cannot be deleted while a plan item buys it
- [ ] All checks pass, French complete

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A planned purchase hides a real shortage if the purchase never happens | Medium | Low | The buy item stays visible on the list; same trust model as meal prep outputs |
| Query count grows | Low | Low | `select_related("food")`, existing fixed-query tests |

## Notes
Decision from the user: "buying food should add to stock, so offset shortage from plan cooking and lower what is required in groceries." The grocery total for a food is the buy quantity plus whatever the recipes still lack after it.
