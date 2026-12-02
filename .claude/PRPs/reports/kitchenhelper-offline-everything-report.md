# Implementation Report: Everything works offline except catalogs (Phase 9)

## Summary
Adding stock (any food, an own food), editing stock lines, adding/changing/removing plan items,
writing/changing/copying/deleting recipes, own foods and custom tools all work without signal.
They are kept in the existing queue, shown as "Not sent yet" cards, and sent oldest first, once.
Plan items no longer have food or stock-item choices (removed earlier), so only recipe-based plan
items needed offline forms.

## What was built (by stage)
- **E1**: `Food.essential` (catalog only; required CSV column; admin; about 100 starter foods),
  `catalog.queries.working_set` and `GET /h/<id>/foods.json` (ETag, members only, cap 600, used and
  own foods never cut), `core/static/core/foods.js` picker with the server's accent-insensitive
  matching, the offline message and "Add as my own food", `POST stock/add/` by `food` id or
  `food_name` + `measure_type` (`inventory.services.add_stock_by_name`), the worker keeps
  `foods.json` and the add page, overlay cards (`offline-overlay.js`).
- **E2**: plan add/edit and stock edit queueable; `SAVED_FORMS` keeps those pages; the plan kind
  travels in the body (the queue sends to the bare path).
- **E3**: recipe create/edit/copy/delete and the own-food form queueable; labels name what was typed
  (`data-label-from`); "Save and add more rows" rests offline (`data-online-only`).
- **E4**: custom tools queueable; overlay on stock, plan, recipes, tools; dating
  (`core.clock`, `kh_occurred_at`, last 14 days, never future) used by `log_event` and plan `finish`;
  "Did you mean …?" review (`catalog/matching.py`, `curation.merge_own_food`,
  `inventory/review_views.py`, `Food.match_dismissed`).

## Validation
`./scripts/checks.sh`: 1480 tests, coverage above 97%; e2e: 19 browser tests including adding stock by
the picker offline, planning and editing stock offline, a recipe written offline, and a food, a recipe
using it and a plan item made offline and sent in order.
Code review (E1) found a cache-poisoning risk in the worker (login page saved as the food list), an
Enter-key navigation, a non-ASCII digit 500, a measure mismatch and view-level rules; all fixed.

## Deviations from the plan
- The plan's `food_name`/`quantity`/`stock_item` plan forms no longer exist (removed in F4 and the
  eat-from-stock removal), so E2 covers recipe-based plan items only.
- The review card is on the Stock page; the sync page has no card (it is not tied to one household).
- The CSV `essential` column is required like every other column (no old-format files: nothing is in production yet).
- None other: the dish form is queueable too (it creates a food in portions on send).

## Not verified
Real phone in airplane mode; browser checks at 320/390/768/1280 px in light and dark; the
accessibility and click-path audits; PostgreSQL run of `catalog/0006`, `0007` and earlier new
migrations; the review page on real data.

## Next steps
- [ ] Review PR(s); ship stages as separate PRs if preferred (they are in one branch).
