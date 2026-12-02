# Implementation Report: Food model F3 (buy food, planned cooked food)

## Summary
- **Buy food** replaces the "bought meal": `Kind.BUY` with `PlanEntry.food` and `quantity` (an amount in the food's unit). The add form searches any food that is bought by amount (not level, not always at hand). Planned buy items are lines of the grocery list ("needed for" the item) and are finished when the food is bought; the "Ready meals" section is gone.
- **Planned cooked food** feeds other items: the food a planned meal prep will make is a future pool in `plans.coverage` (`Output`, `walk`, `Coverage.from_plan`), used after stock, never by the item that makes it, whatever the plan order. The plan item says "Cooked rice: 150 g from your plan (Rice batch)", the grocery list shrinks, and Use soon ideas count it.
- Migrations `plans/0002` (removes bought meals, as decided: no compatibility) and `0003` (columns, constraint).

## Validation
| Check | Result |
|---|---|
| Non-e2e tests | 1371+ passing, mypy clean |
| e2e | New journey (rice batch, rice bowl, buy flour, cook both) and layout (buy form, 320 px, French) pass |
| Migration test | plans 0001 to 0003 on SQLite; PostgreSQL not run here |

## Deviations
- Level and always-available foods cannot be planned to buy (the list already shows a level food when it runs out).
- Only meal prep items produce planned output; a plain cook keeps none by default (D11).

## Not verified
- PostgreSQL run of the migrations; browser checks in light/dark at all four widths beyond the layout test.
