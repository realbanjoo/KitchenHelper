# Plan: Stock as a dense table with a filter panel

## Summary
Seb picked two of the five stock mockups and asked to combine them: the **condensed row layout with editable controls of view E** (dense rows, − / + quantity stepper in the row, Use soon rows pinned with a Cook button, comfortable or compact density) with **filtering and grouping in a panel as in view D** (left panel with place, expiry and category checkboxes and counts; a Filters bottom sheet on phones). The Stock page stops being list + detail pane (built in the desktop plan, D3) and becomes this table. Plan keeps its master-detail.

## Source
Mockups: `/mnt/project-files/ui-stock/index.html` (E and D, light and dark at 390, 768, 1440 and 1920 px; the phone sheet is `D-390-sheet-*.png`). Current code: `inventory/views.py` (`StockListView`), `inventory/templates/inventory/stock.html` and `_stock_pane.html`, `inventory/queries.py` (`stock_for_household`), `core/static/core/master-detail.js`.

## Decisions (Seb to confirm any he disagrees with; work starts on these)
1. **What comes from E:** the dense row (picture, name, − qty +, place, expiry badge with the soon/expired accent, Use or Cook, "..." menu), the Use soon rows pinned at the top, the Comfortable / Compact switch, the Add to stock and History buttons in the header.
2. **What comes from D:** the filter panel (Place, Expiry, Category, counts, Clear filters), the "N of M items" line, the Sort menu, the phone bottom sheet. **Grouping moves into the panel** as a "Group by" choice (Category, Place, None; default Category), instead of E's segmented control above the table.
3. **Not taken:** E's saved-view tabs (All, Use soon, Fridge, ...): the panel replaces them (the old `?where=` links keep working as a place filter). D's row checkboxes and the bulk bar (Use, Move, Throw away for many lines): not asked for, left out. Say so if wanted; it is a separate slice.
4. **Category = the food's aisle** (`Food.aisle`: Produce, Bakery, Meat and fish, Dairy and eggs, Dry goods, Drinks, Frozen, Other). No new field and no migration.
5. **Server first, script second** (same rule as the desktop plan). Filters, group, sort and density are plain GET parameters (`place`, `expiry`, `aisle`, `group`, `sort`, `q`, `density`); the page works with JavaScript off. A small script only submits the panel on change and keeps scroll. The stepper is a real form (POST) per button; the script sends it with `fetch` and updates the row in place.
6. **The − / + stepper:**
   - **−** is "use some": it calls the existing `removal.use_stock` (so earliest-expiry-first, zero-amount removal and the history event stay as they are). **+** adds to the same line and logs an `edit` event through a new service `services.adjust_amount`, never changing expiry or place. A new line (different expiry) is still Add to stock.
   - Step per unit comes from one small table in `catalog/measures.py` (pieces and portions 1, g and ml 50 or 100, kg and L 0.25, ...); **Seb to check the table in the PR** (the existing level steps note says "a proposal in the PRD").
   - Level lines (measured by feel): − steps the level down (existing behaviour), + steps it up; the row shows the level text, not a number.
   - Reaching zero with − removes the line, exactly like Use; the row shows a short "Removed, Undo"? **No undo** (no undo exists elsewhere); the "..." menu and the history page are the record.
7. **Offline:** the stepper forms carry the same `kh_kind=stock` / offline-queue attributes as the Use form, so a tap offline queues the change and the "Not sent yet" overlay appears. Quantity shown is not changed optimistically (it would lie if the queue later fails); the row shows a "waiting" mark instead. Check against `offline-queue.js` before S2.
8. **Phones and tablets do change here** (the earlier "phones never change" rule was for the desktop plan). The mockups show the phone table and the Filters sheet; the phone slice (S3) is separate so the desktop part can ship first.

## What each screen shows
- **Desktop (64 rem and up).** Header (household name, Add to stock filled, History). Use soon card as in D (kept: it holds the recipe ideas). Below, two columns: filter panel 14 rem on the left, table on the right. Table header: Item, Qty, Expires, Place, sortable (Item, Expires, Place). Rows 54 px comfortable, 40 px compact. Group headers (collapsible, with the count) follow "Group by"; Use soon rows are pinned above the groups with the amber accent, as in E.
- **Row keeps** everything the card shows today: name, quantity, place, expiry badge and accent, "from <source>", Use, Cook with this (shown as **Cook** on Use soon rows). Move, Edit and Throw away sit in the "..." menu (a `details` element; no JavaScript needed).
- **Tablet (48 to 64 rem).** Panel collapses to the Filters button and sheet; table keeps four columns.
- **Phone.** Rows become two lines (name and expiry badge; stepper and place); Filters button with a count, removable filter chips under the search box, bottom sheet with "Show N items" (a `dialog`, closes on Escape, focus trapped by the element itself).
- **Removed on Stock:** the detail pane, the row link, `?item=` and `fragment=1`. `master-detail.js` stays for Plan only.

## Slices (one PR each, in this order, write the test first)
### S1. Filter, group and sort on the server — M
- `inventory/queries.py`: `StockFilter` (frozen dataclass parsed from the request: places, expiry buckets, aisles, text, group, sort) and `filter_stock(rows, f)`; `facet_counts(rows, f)` returns the counts shown in the panel (each facet counted with the other filters applied, as D shows); `group_rows(rows, f)` returns Use soon rows first, then groups in aisle or place order (aisle order from `AISLE_ORDER`). Expiry buckets: expired, soon (existing `ExpiryStatus` rule), next 2 weeks, later, no date. One database query still.
- `StockListView`: parse, pass `filter`, `groups`, `counts`, `total`; keep `where` and `use` working; ignore unknown values.
- Tests: pure unit tests for each bucket and edge (today, tomorrow, 14 and 15 days, no date), multi-select within a facet is OR and across facets is AND, counts, grouping order, text search matches names in English and French, unknown parameters ignored, other household's data never appears (view test), one query.

### S2. Dense table, stepper and panel on desktop — L
- `services.adjust_amount` (+) and a thin `StockStepView` (POST `stock/<id>/step/` with `direction=down|up`) that calls `removal.use_stock` or the new service; same household checks as `ItemView`; redirect back to the list with its filters (`came_from`).
- `measures.py`: the step table (decision 6).
- Templates: `stock.html` reduced to the page shell; new partials `_stock_filters.html` (panel), `_stock_table.html`, `_stock_row.html` (used by the table; the old card markup is deleted, not kept). Delete `_stock_pane.html`.
- `app.css`: table, row, panel and group rules inside `@media (min-width: 64rem)` first; tokens only (`--space-*`, radii, colours), compact density as a `data-density` attribute on the table; 44 px hit area for − and + even in compact (padding, not size).
- `core/static/core/stock-table.js` (new, plain JavaScript, no dependency): submit the panel on change (debounced search), fetch the stepper forms and swap the row, remember the density in `localStorage`, keyboard: arrows are not hijacked, Tab order is panel, table, rows left to right.
- Remove the Stock parts of `master-detail.js` wiring (`data-master-detail` on `stock.html`) and of `app.css` `.split-*` rules that only Stock used; Plan keeps them.
- Tests: view tests for the step endpoint (down, up, to zero, level lines, portions, other household 404, non-member 403); template tests that each row shows what the old card showed; e2e (`tests/e2e/test_inventory.py`, `test_desktop_layout.py`): click + changes the number without a page load, filter checkbox updates the rows and the counts, group by Place regroups, Clear filters, compact density persists on reload, keyboard path through the panel, no sideways scroll at 1024, 1280, 1440 and 1920 px.

### S3. Tablet and phone — M
- Filters button, chips and bottom sheet (`dialog`), two-line row, the same partials with CSS only; the sheet submits the same GET form as the panel.
- Tests: e2e at 320, 360, 390, 414 and 768 px: no sideways scroll, sheet opens and closes (button, Escape, "Show N items"), filters survive reload and Back, 44 px targets on −, + and Use.

### S4. Documentation and offline check — S
- `docs/design-direction.md` section 3.5: replace the Stock master-detail text with the table and panel; French strings checked (`makemessages`, fill `locale/fr`), including "Group by", "Sort", "Comfortable", "Compact", "N of M items", "Show N items", "Clear filters".
- Offline: queued stepper taps show as "Not sent yet" and are sent in order; `sw.js` caches the Stock page for the filter URLs it already caches (check how it treats query strings first, as the desktop plan noted).
- Delete this plan from the tree when merged (history keeps it).

## Validation
```bash
KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh ./scripts/checks.sh
```
Plus, before each UI PR: screenshots at 320, 390, 768, 1280, 1440 and 1920 px, light and dark, EN and FR, attached to the PR; keyboard order, focus and contrast checked; one filled button per page (Add to stock), back link top left on the pages that have one.

## Risks
- **Quantity − / + on mixed units:** wrong steps are annoying (50 g of rice vs 1 egg). Mitigation: the step table is one reviewed place; long-press or tap on the number opens the existing Use form for exact amounts.
- **Accidental taps change stock:** the stepper writes immediately. History records each tap; consider merging taps within a few seconds into one event (S2 decision, not in the first cut).
- **Long stock (100+ lines):** the table renders all rows (as today); filters cut it down; revisit paging only if it is slow with a large seeded stock.
- **Query strings and the service worker:** more URL variants to cache; the offline check in S4 must come before release.
- **Removing the Stock detail pane** deletes behaviour that was just built (D3); the history of that PR stays in git.

## Not building
Saved views as tabs, bulk actions, drag to reorder, a "card or table" toggle, a new category field, optimistic quantity updates while offline.
