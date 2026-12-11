# Implementation Report: Recipes (Phase 3)

## Summary
A new `recipes` app gives each household a recipe list: the shared catalog recipes (loaded whole from four CSV files, never overwritten) and the household's own. A recipe page scales amounts to the number of servings (display only), shows which required tools the household lacks, and offers Copy (catalog recipes) or Edit and Delete (own recipes). Households write recipes in one form with repeating ingredient, step and tool rows, typed by name with suggestions. A tab bar now reads Stock / Recipes / Tools / Members. Admins can edit shared recipes in the Django admin.

## Assessment vs Reality

| Metric | Predicted (Plan) | Actual |
|---|---|---|
| Complexity | Large | Large |
| Confidence | 7/10 | 7/10: reviews found real bugs (admin crashes, copy race, malformed CSV rows), none structural |
| Files | about 45 | 54 changed files, about 6,200 lines added, 965 tests in total |

## Tasks Completed

| Checkpoint | Content | Status |
|---|---|---|
| A | Models, constraints, migrations, scaling arithmetic | Done |
| B | Recipe CSV parsing and seeding after ingredients and tools | Done |
| C | Rules (create, update, delete, copy) and read models | Done |
| D | List and detail pages, Recipes tab | Done |
| E | Recipe form, create and edit pages, safe return from creating a custom ingredient | Done |
| F | Tool ownership on the recipe page | Done (part of C and D) |
| G | Admin, French strings, docs, browser journey, reviews | Done |
| H | Workbook (.xlsx) export and import | **Not done: follow-up** |

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static analysis | Pass | ruff, format, mypy (strict on `recipes`), bandit |
| Unit and integration tests | Pass | 965 tests, 96.6% coverage |
| Browser (Chromium, phone size) | Pass | 4 journeys; recipe journey includes Enter to save and no sideways scroll at 320 px |
| Migrations | Pass | `makemigrations --check` clean |
| Real Docker image, PostgreSQL, real phone | Not verified | Not available here |

## Reviews
Three review agents (code quality, Django, security) read the branch. Fixed:
- Admin forms crashed with a server error on an incomplete form (missing French name, empty ingredient or tool) or an amount that does not fit the ingredient's measure. They now show form errors.
- A very long `?servings=` value caused a server error.
- Copy: a double tap could fail with a server error; copying queried the database once per line.
- Forged formset row counts could make the server build thousands of forms; they are now capped.
- A malformed CSV row (wrong field count) left a half-formed catalog recipe seeded for good; it now drops the recipe it belongs to.
- CSV amounts accepted underscores and exponents; zero display measures were accepted.
- A tiny scaled weight showed as "0 g"; a tool listed twice kept only the first row's "needed" flag.

Not changed, on purpose:
- The recipe list loads every visible recipe and filters in Python. Fine for 500 recipes plus a small catalog; add pagination if the catalog grows.
- A duplicate recipe key in the CSV drops both rows' recipe (the message does not say so).
- The detour to create a custom ingredient opens in a new tab so what was typed is kept; the page it opens still says "Create and add to stock".

## Deviations from Plan
- Checkpoint H (workbook export and import) is left for a follow-up pull request. It is a large, security-sensitive piece (a new file format with size and formula limits) and the rest stands on its own.
- Copying a catalog recipe opens the edit page instead of the detail page, so the copy can be changed at once.

## Files Changed
See the pull request. New: `recipes/` (models, scaling, csv_io, seeding, services, queries, forms, views, urls, admin, templates, migration), `tests/recipes/`, `tests/e2e/test_recipes.py`. Edited: `catalog/seeding.py`, `inventory/` (RESTRICT migration, safe `next`), `households/` (tab bar, mixin), `core/static/core/app.css`, French catalog, docs.

## Next Steps
- [ ] Merge, run Preview cleanup once, then Preview on `main` to check the real server.
- [ ] Phase 3 follow-up: workbook export and import.
- [ ] Phase 4: meal plans.
