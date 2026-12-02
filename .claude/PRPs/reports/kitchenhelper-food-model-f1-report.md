# Implementation Report: one Food type (food model, F1)

## Summary
`catalog.Ingredient` became `catalog.Food` (ids kept) and absorbed household custom ingredients and prepared dishes. A food is a catalog food (no household, a unique key, both names) or a household's own (one name in `name_en`, no key). New measure type `portions` (unit `portion`). `StockItem.food`, `StockEvent.food` and `RecipeIngredient.food` replace the old references; `StockKind`, `CustomIngredient`, `KnownDish` are gone. Dishes are stock of a household food in portions (`dish_food`). The UI says food (aliment) everywhere.

## Catalog files (no backward compatibility)
`foods.csv` replaces `ingredients.csv` (every column required, `aisle` included); `recipe_ingredients.csv` uses `food_key`. Old files are rejected naming the missing column. `starter-catalog/` is converted and checked by `scripts/check_catalog.py` (also run by the tests); the external catalog repository still has to be converted (plan task F1.4b, not done here).

## Data (decision D15)
The migrations keep the catalog and discard household data that cannot be converted: stock, history, known dishes, eat and bought plan items, and household recipes that used a custom ingredient (removed whole with their plan items). The purge is its own migration (needed on PostgreSQL). Take a backup before deploying.

## Validation
`./scripts/checks.sh` green (1,322 tests, ruff, mypy, bandit, coverage above 80%); 8 browser tests green. New tests: Food constraints and portions, migration from the previous schema, name clashes (dish vs measured food, catalog names), admin scope and measure guard, starter catalog completeness.

## Review findings fixed
- Purge in its own migration; constraints tightened (household foods need `name_en`, catalog keys not empty).
- Dish names never block cooking or shopping (`Pesto (dish)`), dishes reuse an existing dish under a recipe's other-language name, a catalog portions food of the same name is used as is, own foods cannot copy a catalog name, dishes do not count against the foods limit.
- The food admin lists catalog foods only and a food in use keeps its measure (admin and CSV update).

## Not done (planned later)
- Output foods for the 12 catalog recipes and the "complete" catalog (F2); converting the external catalog repository (F1.4b).
- PostgreSQL run of the migration test (SQLite only here).
- French "Food/Aliment" wording check by eye on every screen.
