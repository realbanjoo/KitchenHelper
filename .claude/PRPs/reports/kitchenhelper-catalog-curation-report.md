# Implementation Report: Catalog curation (Phase 8)

## Summary
Admins get a **Curation** area (admin top bar) to review households' own foods, recipes and tools,
promote them into the catalog, or merge foods into a catalog food. Every step is previewed, confirmed
against the preview's counts, runs in one transaction and is recorded in `CatalogChange`.

## Tasks Completed
| # | Task | Status | Notes |
|---|---|---|---|
| 1 | Tests first (services, views) | Done | 28 service tests, 7 view tests |
| 2 | Queries (grouped custom foods, recipes, tool names) | Done | `catalog/curation_queries.py` |
| 3 | Promote food + preview, unit change with factor | Done | level/amount refused, rounding to zero refused |
| 4 | Merge foods | Done | repoint, convert, sum same-recipe lines, recipe outputs, plan items |
| 5 | Promote recipe / tool | Done | blockers listed; tool owners and recipe lines re-linked |
| 6 | `CatalogChange` record | Done | migration `0005_catalogchange` |
| 7 | Views and templates | Done | list tabs, form, preview/confirm |
| 8 | E2E in browser | Not done | covered by integration tests only; not checked in a browser |
| 9 | Docs, PRD, French | Done | `docs/operations.md`, `docs/development.md`, PRD row complete |

## Validation
`./scripts/checks.sh`: ruff, mypy, bandit, Django checks, migrations check, 1445 tests, coverage 96.95%.

## Deviations
- Merge uses one conversion factor for all selected sources (same-name foods); foods with different
  units are merged in separate steps.
- Promote recipe and tool have a preview with counts only; no per-row example numbers.
- No Playwright e2e and no browser checks at 320/390/768/1280 px or accessibility audit of the new admin pages.
- Handles `PlanEntry` buy items for now; the planned-buy removal plan will delete that code.

## Not verified
PostgreSQL run of migration 0005, real data volumes, admin pages in a browser.

## Review fixes (Django review, 9 findings)
Fixed: factor applied only to sources whose measure differs (rejected otherwise); duplicate recipe lines summed only in recipes the merge touched; preview flags amounts that lose over 1% precision or overflow the column; event units updated when the measure changes with factor 1; merge sources locked; promote recipe locked and rechecked; duplicate catalog names refused; tool names matched like the list (accent, case, spaces) with a real preview; confirm now needs a preview token.
Left as is: `measure_quantity` ("3 pots") on recipe lines is not rescaled; the token compares counts, not rows; a key race gives a 500 instead of a form error.
