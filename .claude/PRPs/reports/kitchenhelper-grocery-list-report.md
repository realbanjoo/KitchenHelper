# Implementation Report: Grocery list (Phase 5)

## Summary
The grocery list is derived on every request from the plan and the stock (nothing stored): To buy, Running out, Ready meals, Tools. One "Record shopping" review page pre-fills every line (smallest covering pack, catalog place and expiry), and saving applies everything in one transaction. Navigation is now Stock, Recipes, Plan, Groceries, More (Tools and Members under More).

## Tasks completed
Checkpoints A to E of the plan: navigation, suggestions and queries, `record_shopping` service, review page, plan link, French, docs, e2e journey.

## Validation
- `./scripts/checks.sh`: ruff, mypy, bandit, Django checks, tests with coverage above 80% (about 97%).
- e2e: grocery journey (plan, list, shop with Enter, stock, list empty) and every new page at 320, 390, 768, 1280 px in light and dark, English and French.

## Deviations
- Form field names come from line identity (`buy_i_<pk>`), not position: positional names broke when French sorts lines differently.
- `GroceryList.signature` includes missing amounts, so an amount change makes the list stale.

## Review findings fixed
- Double submit and level-lot races: `record_shopping` locks the household row before reading the list.
- Field errors moved out of labels; place errors are now shown.

## Known gaps (left on purpose)
- Error summary is not linked to fields and inputs have no `aria-invalid` (accessibility review, high).
- The five-tab bar may break "Groceries" mid-word at 320 px (`overflow-wrap: anywhere`); clipping test passes, wording to confirm by eye.
- A list over 100 lines cannot be saved in one go (`MAX_LINES`), and about 250 lines exceed Django's 1000-field POST limit.
- Possible field-name collision between custom tools whose names differ only by punctuation.
- Matching planned cooked output against needs is Phase 6.
