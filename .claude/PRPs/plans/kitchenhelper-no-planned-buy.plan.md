# Plan: No planned buy; purchases only come from shopping (food model F4, revised)

## Summary
Remove "buy" as something a person can plan. People plan **cooking** (and meal prep, eating a
stored dish). The grocery list is worked out from that plan minus stock, as it already is. What was
bought is recorded on the grocery list, **live in the shop or later at home**; recording it adds to
stock, and because the list and every shortage are computed from stock, the shortages drop and the
list shrinks by themselves. No plan item stands for a purchase, so nothing needs to "offset" it.

This replaces the earlier idea of letting a planned purchase offset shortages (written before
this correction) and drops the F3 buy-food plan item together with its `CASCADE`/`RESTRICT` question.

## User Story
As a household member, I plan what I cook, read the grocery list that follows, and tick what I
bought (in the shop, or once home), so that stock and shortages are right without planning purchases.

## Problem → Solution
F3 added `Kind.BUY` (a plan item with a food and a quantity) that people could create, which also
fed the grocery list and had its own finishing rules. → Delete it. The list is derived only from
planned cooking and prep, the "running out" level foods and missing tools; recording shopping is
the only way purchases enter stock.

## Metadata
- **Complexity**: Medium (about 20 files, mostly deletions and test rewrites, one migration)
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`, Phase 6 follow-up (F4)
- **Where it ships**: on the open PR branch `claude/ecc-guide-3zmqs7` (PR #36) *before* it merges, so buy-as-plan-item never reaches `main`. It still adds a forward migration (not an edit of F3's), because previews may already have applied F3's.
- **Estimated Files**: ~20

---

## UX Design
### Before
```
Plan > Add > kind: cook | meal prep | eat stored dish | BUY food + quantity
Groceries: lines from recipes + lines from buy items
```
### After
```
Plan > Add > kind: cook | meal prep | eat stored dish
Groceries: lines from planned cooking/prep, running-out level foods, missing tools
Shop (or at home): tick what you bought, edit the amount, save  -> stock grows, list shrinks
  Saving in two goes works: tick some now, the rest stays on the list (also offline, queued)
```
### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Plan add form | has a "buy" kind with food and quantity | cook, prep, eat only | removes `food_name`/`quantity` fields |
| Plan list | buy items shown with "Done" | none | existing buy items are deleted by the migration |
| Grocery list | buy lines + recipe shortages | recipe shortages and running-out only | `needed_for` lists only planned meals |
| Ready meal or takeaway planned as a bought meal | possible before F3, replaced by buy food in F3 | not plannable | add the dish to stock when bought ("Add a dish"), then plan "eat" |

---

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `plans/models.py` (`Kind`, `food`, `quantity`, the kind constraint) | What to remove and how the constraint is written |
| P0 | `plans/services.py` (`EntryInput.food_name/quantity`, `_resolve_food`, `_buy_fields`, `MAX_BUY_AMOUNT`) | Buy rules to delete |
| P0 | `plans/forms.py`, `plans/views.py`, `plans/queries.py` (`_amount_text`, `ItemView.from_plan`), `plans/templates/plans/entry_form.html`, `_item.html` | UI to simplify |
| P0 | `groceries/queries.py` (`_merge_shortages` buy branch), `groceries/services.py` (`_finish_buy_items`, `record_shopping`) | The list and the shopping record |
| P1 | `plans/coverage.py` | Unchanged: planned meal prep outputs still feed other recipes |
| P1 | `plans/migrations/0002_*`, `0003_buy_food.py` | What the new migration must undo |
| P1 | `tests/helpers.py` (`buy_food`, `buy_entry`), the tests listed by `grep -rn "buy_entry\|Kind.BUY" tests` | Tests to delete or rewrite |
| P2 | `docs/development.md`, PRD | Wording to correct |

## Files to Change
| File | Action |
|---|---|
| `plans/models.py`, `plans/migrations/0004_remove_buy.py` | Remove `Kind.BUY`, `food`, `quantity`, their constraint; migration deletes existing BUY entries first, then drops the columns and rewrites the kind constraint (state and SQL on both SQLite and PostgreSQL, in separate migration steps if needed) |
| `plans/services.py`, `plans/forms.py`, `plans/views.py`, `plans/queries.py` | Remove buy fields, `_resolve_food`, `MAX_BUY_AMOUNT`, buy display |
| `plans/templates/plans/entry_form.html`, `_item.html` | Remove the buy kind and its fields |
| `groceries/queries.py`, `groceries/services.py` | Remove the buy merge branch and `_finish_buy_items`; `record_shopping` only adds stock (and tools, dishes) |
| `core/templates/core/*` / allowlist | `tests/core/test_offline_forms.py` no longer builds buy entries; `plans:done` stays for other kinds |
| `locale/fr/LC_MESSAGES/django.po` | Drop obsolete strings |
| Tests | Delete buy tests, add the "shopping drops shortages" tests below |
| `docs/development.md`, PRD, F3 report note | Correct the description |

## NOT Building
- Any way to plan a purchase, or to reserve purchases for a recipe.
- Netting a purchase against shortages by plan arithmetic (shopping changes stock, which already does it).
- Changing the one-save-per-trip grocery checklist (partial saves already work).
- Restoring "bought meals" as a plan kind.

## Step-by-Step Tasks
1. **Tests first**: add a test that recording shopping for a recipe's shortage empties that shortage and the list; a partial purchase lowers the line; a second recording finishes it; plan add form has no buy kind and posting `kind=buy` is rejected; a migration test (`tests/migrations/`) that BUY entries are deleted and columns dropped while cook/prep/eat/stock entries survive. Run them: the buy ones fail.
2. **Remove buy from the plan app** (model, services, forms, views, queries, templates) and write migration `0004`.
3. **Remove buy from groceries** (`_merge_shortages` branch, `_finish_buy_items`, shopping result fields tied to buy).
4. **Delete the buy tests and helpers** (`buy_food`, `buy_entry`) or rewrite them to plan cooking; keep the e2e journeys (`test_food_plan.py`, `test_layout.py`) on cook/prep only.
5. **Offline**: the allowlist test and the queue are unaffected except where they used a buy entry to render a plan page.
6. **Docs, French, PRD, F3 report**: say that F3 delivers "planned cooked food feeds other recipes" only.
- **GOTCHAs**: delete BUY rows before altering constraints; PostgreSQL cannot alter a table that has pending deferred trigger events in the same transaction, so keep data deletion and schema change in separate migrations (see `recipes/0003`–`0005`); the `Kind` choices change needs a state migration; `FoodAdmin` deletes are now unaffected by plan items (no `PlanEntry.food`).

## Testing Strategy
| Test | Expected |
|---|---|
| Recording shopping for a planned recipe's shortage | shortage and grocery line gone, stock holds the bought amount |
| Buying more than needed | stock keeps the surplus; list empty |
| Buying less than needed | line shows the remainder |
| Plan form | no buy kind, `kind=buy` refused |
| Migration | BUY entries removed; other kinds intact; constraint accepts cook, prep, eat, stock |
| Query counts | grocery and plan pages still use a fixed number of queries |

## Validation Commands
```bash
export KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh
./scripts/checks.sh && uv run pytest -m e2e -q
```

## Acceptance Criteria
- [ ] No plan item can be a purchase; existing ones are removed
- [ ] The grocery list comes only from planned cooking/prep, running-out foods and tools
- [ ] Recording shopping (live or later, online or queued offline) is the only way purchases reach stock, and shortages drop accordingly
- [ ] Checks pass, French complete, docs corrected

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| People used buy items as a shopping reminder | Medium | Low | The list is derived from the plan; ad-hoc items are not a feature (not asked for) |
| Previews already applied F3's migration | Medium | Low | Forward migration, previews are throwaway |
| Ready-meal planning lost | Low | Low | Add the dish to stock when bought, then plan eat |

## Notes
- User decision: "The user is not supposed to plan a buy. They plan cooking, see the planned groceries, then update what they bought live or once back home."
- Because F3 (PR #36) has not reached `main`, the cleanest result is to land this on the same branch before merging.
