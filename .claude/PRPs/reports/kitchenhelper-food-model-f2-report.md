# Implementation Report: Food model F2 (every recipe makes a food)

## Summary
Every recipe now has `output_food` and `output_amount` (the amount for its stated servings, in the
food's unit, scaled with the portions). A household recipe defaults to a portions food named like
the recipe. Cooking stores the output (a meal prep keeps all of it by default, a plain cook none)
as stock of that food. The starter catalog is complete: 12 dish foods, `cooked_rice` and
`cooked_pasta` as staple recipes, 14 recipes in all.

## Validation
| Check | Result |
|---|---|
| `./scripts/checks.sh` (ruff, mypy, bandit, Django checks, tests, coverage) | Pass, 1357 tests, 97% coverage |
| `pytest -m e2e` | Pass (one stale field name fixed) |
| Migration test (recipes 0003-0005) | Pass on SQLite; PostgreSQL not run here |
| Catalog `scripts/check_catalog.py` | Pass |

## Deviations
- Migrations split in three (columns, data, required) because PostgreSQL cannot alter a table with pending deferred trigger events in the same transaction.
- Catalog recipes are deleted by the migration and reseeded; household recipes are backfilled (no backward compatibility, as decided).

## Not verified
- PostgreSQL run of the migrations; browser checks at 320/390/768/1280 px in light and dark.
- Catalog repo PR still to be opened (new recipes.csv columns); merge order: app preview with `KH_CATALOG_GITHUB_REF`, catalog PR, deploy.
