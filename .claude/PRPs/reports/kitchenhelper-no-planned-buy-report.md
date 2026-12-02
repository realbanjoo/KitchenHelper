# Implementation Report: No planned buy (6c, F4)

## Summary
`Kind.BUY`, `PlanEntry.food`, `PlanEntry.quantity`, the buy rules in plan services/forms/views/queries,
the "Done" button and `plans:done` URL, the buy branch of the grocery list and `_finish_buy_items`
are removed. Migrations `plans/0004_remove_buy_items` (deletes existing buy rows) and
`0005_remove_buy_columns` (drops columns, rewrites the kind constraint) are separate steps for PostgreSQL.
Shopping recorded on the grocery list is the only way purchases reach stock; shortages and the list shrink
because they are computed from stock. Curation (Phase 8) no longer touches plan items.

## Validation
`./scripts/checks.sh`: 1432 tests, coverage 96.95%; 14 e2e tests pass.
New tests: migration test (buy rows deleted, cook rows kept, columns dropped), shopping empties a shortage, a smaller purchase leaves the rest, `kind=buy` is refused/not offered.

## Consequences
- A ready meal or takeaway cannot be planned: add the dish to stock ("Add a dish"), then plan "eat".
- Existing planned buy items are deleted by the migration.

## Not verified
PostgreSQL run of migrations 0004/0005; browser look at the plan and grocery pages after the change.
