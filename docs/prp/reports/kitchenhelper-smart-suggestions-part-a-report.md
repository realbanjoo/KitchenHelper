# Implementation Report: Smart suggestions, Part A (Use soon)

## Summary
New read-only `suggestions` app. `use_soon(household, only=None)` lists ingredients expiring within 3 days that the plan does not (fully) use, up to 5 recipe ideas that use them, and expiring prepared dishes not planned. Shown as one shared card on the Plan page and the Stock page; on Stock, lines expiring soon get "Cook with this" (`?use=<key>`, filtered card with "Show all") and dishes get "Plan to eat it". Nothing is ever added automatically: the links open the existing add form pre-filled.

## Validation
`./scripts/checks.sh` green (1,319 tests, ruff, mypy, bandit, coverage above 80%); 8 browser tests green (new Use soon journey; every page at 320 to 1280 px, light and dark, English and French, with an expiring item).

## Review findings fixed
- Level ingredients show their real level (not "Full").
- "Cook with this" / "Plan to eat it" only appear for what the card actually flagged; the place filter is kept in the links.
- Distinguishing hidden names on repeated links, `role="list"`, focusable card for the `#use-soon` jump, decorative separators hidden from screen readers.

## Deviations
- Shared helpers made public in `plans/coverage.py` (`needs_of`, `lines_of`, `plan_needs`) and `recipes.queries.visible`.

## Known gaps (decided or left)
- Expired items are not suggested (decision D3).
- The plan is taken to use the soonest-expiring lines first; documented in `_classify`.
- "missing N" uses one string for singular and plural in English only (French differs).
- Part B (recipe output amount, planned output in the balance) is not started.
