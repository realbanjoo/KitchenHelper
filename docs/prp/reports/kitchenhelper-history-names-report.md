# Implementation Report: Ingredient names in the stock history

## Summary
History events keep a link to the catalog ingredient (`StockEvent.ingredient`); the page shows its name in the reader's language. `item_name` stays as the fallback (dishes, custom ingredients, removed catalog entries). A data migration links old events where a name matches exactly one catalog ingredient, the event is not a dish, and the household has no custom ingredient with that name.

## Validation
`./scripts/checks.sh` green (ruff, mypy, bandit, Django checks, tests, coverage above 80%). 13 new tests: add, use up, discard, move, edit, cooking, custom and dish names, renamed and deleted catalog entries, query count, backfill rules (including idempotence).

## Deviations
- Added an autouse test fixture that resets the active language after each test: a request with a French cookie leaked French into later tests.

## Known gaps
- Old events with an ambiguous or unmatched name keep the language they were logged in.
- Prepared-dish names (recipe name saved in the cook's language) are unchanged.
