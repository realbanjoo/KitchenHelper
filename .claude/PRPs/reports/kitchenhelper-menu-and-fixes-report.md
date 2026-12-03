# Implementation Report: landing page, dish screen, menu submenus, catalog format

## Summary
1. Creating a household or joining one (signed in or new person, and the "Open the household" button) now lands on Stock. The members page stays under More.
2. The separate "Add a dish" screen, form, route and button are gone. "Add food that is not in the list" now offers "Portions (ready meals, leftovers)", so hand-entered ready meals are still possible. Cooking leftovers (`inventory.services.add_dish`) is unchanged.
3. Language and Theme are two submenus with an inline icon each (globe, palette), opening one closes the other.
4. The catalog repository's `foods.csv` lacked the required `essential` column. Fixed in `realbanjoo/kitchen-catalog` (separate PR).

## Deviations from Plan
- Review fixes: open submenu arrow no longer flips; Escape follows the focus (closes the submenu only when focus is in it); tabbing out of the menu closes it; the outer menu button is named "…, menu" for screen readers; both choice groups carry `role="group"` and a label; the theme status line is cleared first so a repeated choice is read again.
- `suggest_dish` (only used by the removed screen) was deleted with its test; unused French strings of the dish screen removed.
- Service worker and prefetch patterns no longer list the dish URL.

## Validation
`./scripts/checks.sh`: 1539 passed, 97% coverage. `uv run pytest -m e2e`: 35 passed. Screenshots of the submenus at 320 px, light and dark (closed, Language open, Theme open) looked right.
Catalog: with the app's `parse_foods`, the old file was rejected with "Missing columns: essential"; the new one parses (128 foods, 0 errors).

## Not done / unverified
- A real seeding run from the private GitHub source into a database (no token here): only the parser was run on the files.
- Whether "cannot use catalog" was exactly this error is inferred from the code, not from your screen.
- No axe scan, no screen-reader test, `click-path-audit` skill not run (browser tests cover the click paths); screenshots only of the menu, not of every page.
- A hand-entered dish whose name already exists now says "You already have something with this name" instead of merging into the existing one (the search finds existing foods).
- `inventory.services.add_dish` now has only cooking and tests as callers; left in place.
