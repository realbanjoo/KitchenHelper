# Plan: Desktop and large-screen layout

## Summary
On wide screens the app is a phone column in the middle: everything sits in a 72 rem (1152 px) frame, so a 1920 px screen has about 400 px of empty paper each side and only three card columns. Seb picked these directions from the mockups (see "Source"): **1C** wider frame with a right rail, **2A** side menu with icons, **3C** master-detail for Stock, **4C** recipe hero with a facts strip, **5C** master-detail for the Plan. Phones and tablets keep today's layout.

## Source
Mockups and the screenshots of the current app: `/mnt/project-files/ui-desktop/index.html` (published as the "KitchenHelper: desktop UI proposals" artifact). This plan changes section 3.5 of `docs/design-direction.md`.

## Hard constraint: phones and tablets do not change
- Every new rule sits inside `@media (min-width: 64rem)` (or a wider query). The base rules and the existing 48 rem tablet block are not edited, only added to.
- Below 64 rem: no right rail (the rail content stays in its current place in the page), no master-detail (rows are today's cards and link to today's pages), no hero strip (today's header).
- Acceptance is a screenshot comparison: 320, 360, 390, 414 and 768 px must be pixel-identical to `main` for every page touched (Stock, Recipes, Recipe, Plan, Groceries, More), light and dark.

## Decisions
1. **Master-detail: server-rendered pages first, JavaScript pane swap on top.** The list pages (Stock, Plan) accept `?item=<id>`; the server renders the list and the detail pane for the selected item (default: the first). This is the no-JS and offline fallback and the link target of every row. A small script (progressive enhancement, from 64 rem up only) intercepts row clicks, fetches the detail fragment, swaps the right pane and keeps the list scroll position. Below 64 rem the pane is hidden with CSS, the script does nothing, and rows keep their normal links to today's detail/edit pages. Seb chose this over the pure server-rendered option to keep list scroll and avoid a page load per click.
2. **No data model or view-logic change.** Panes reuse the existing row and detail context.
3. **Content width:** frame about 88 rem (1408 px) centred, menu 13 rem, content grid fills the rest. Right rail 18 rem on Stock and Plan only.
4. **French:** every new string is translated (EN and FR); tab labels must still fit.

## What each screen shows
- **Stock (3C).** Left list, right detail. Each list row keeps everything the card shows today: name, amount, place, the expiry badge with its soon/expired colour and the left accent, the "from <source>" text, **Use**, and **Cook with this** when it applies. The detail pane holds Move, Edit, Throw away, the cook ideas for that food, and its history. The filters (All, Fridge, Freezer, Cellar, Pantry), Add to stock and History stay above the list. The "Use soon" box moves into the right rail (1C).
- **Plan (5C).** Left list, right detail. Each row keeps: title, kind badge, portions, the note, "Covered by your stock" / "Short: ...", the "from your plan" lines and "Missing tool: ..." (with the red accent when something blocks it). The detail pane holds **Cooked** (the one filled button), Edit, Remove and the full shortage and source lines. List order stays the order items were added, because stock is taken in that order. No dates anywhere.
- **Recipe (4C).** Hero header: title, makes/portions, **Plan this** (filled) and Edit, and a facts strip (preparation, cooking, keeps, number of foods). Below it: Foods and Tools in the left column (sticky), Steps on the right (max 65 characters wide).
- **Rail (1C).** Stock: Use soon. Plan: Use soon and the "to buy for the plan" summary with a link to Groceries.
- **Menu (2A).** The existing 13 rem side menu with an icon per tab (inline SVG from `core/_icon.html`), flush with the content column; household name on top. Tablet tab row and phone bottom bar unchanged.

## Slices (one PR each, in this order)
### D1. Frame and menu (1C frame, 2A) — S/M
- `app.css`: new `--content-width` token and a `min-width: 64rem` block for the 88 rem frame; icons in `.tab` (the markup `_tabs.html` gains an icon span that is hidden below 64 rem, so the phone bar looks the same).
- Doc: update section 3.5 of `docs/design-direction.md`.
- VALIDATE: layout test and screenshot comparison (below).

### D2. Recipe page hero (4C) — S
- `recipes/detail.html`: facts strip and hero block (below 64 rem it renders as today's heading and meta line).
- Tests: existing recipe view tests still pass; add one for the facts values (portions, times, keeps, food count).

### D3. Stock master-detail and rail (3C, 1C) — M/L (write the test first)
- `inventory` view: read `?item=`, validate it belongs to the household (404 otherwise or fall back to the first), add `selected` to the context. No new service logic.
- Templates: split the stock row into a partial used by both the card (today) and the master row; add the detail pane partial; move "Use soon" markup into a rail wrapper (placed after the list below 64 rem, in the rail at 64 rem and up).
- Keyboard and a11y: the list is a `nav`/list of links with `aria-current` on the selected row; the pane is a labelled region; focus order is list, pane, rail.
- Tests: view test for `?item=` (member, non-member, other household's id, unknown id); a browser test that the selected row and pane match; a layout test that rows below 64 rem are unchanged.

**JavaScript pane swap (part of D3, reused by D4):**
- New `core/static/core/master-detail.js`, loaded only on the two list pages, active only when `matchMedia('(min-width: 64rem)')` matches (and reacts to the media query changing, e.g. a window resize or rotation).
- Fragment endpoint: the same URL with `?item=<id>` and an `X-Requested-With`/`?fragment=1` variant that returns only the pane HTML (same template partial as the full page, so there is one source of truth). Validate household and item as for the full page.
- Click: `fetch` the fragment, swap the pane, mark the new row `aria-current`, `history.pushState` the `?item=<id>` URL; `popstate` (back/forward) restores the previous pane without a reload; the list's scroll position and filter are untouched. Modified clicks (ctrl/cmd, middle button) and a failed fetch fall back to normal navigation.
- Focus and a11y: after a swap, move focus to the pane heading (`tabindex="-1"`) and announce the change through the pane's `aria-live="polite"` region; Escape or Tab returns to the list; the row stays a real link so keyboard and screen reader users get the same behaviour; respect `prefers-reduced-motion` (no transition).
- Offline: the fragment URL is added to the service worker's cached pages and to the prefetch list in `offline-prefetch.js` and `sw.js` (check how they treat query strings first), so a cached item opens offline; when it is not cached, fall back to the offline page as other navigations do. Actions that write (Use, Cooked) keep going through the existing forms and the offline queue.
- Tests: browser tests for click swaps the pane without a full reload and keeps list scroll; back button restores the previous item; focus lands on the pane heading; with JS disabled, `?item=` full page works; offline, a prefetched item opens; below 64 rem the script does not intercept (a click navigates to the detail page). Unit test that the fragment equals the pane inside the full page for the same item.

### D4. Plan master-detail and rail (5C) — M
- Same pattern as D3 on `plans`; the detail pane reuses `_item.html` content; rail with Use soon and a "to buy" summary linking to Groceries.
- Tests: as D3 plus: Cooked, Edit and Remove still go to the existing pages and return to the selected item.

### D5. Groceries and Recipes list on wide screens — S (only if wanted after D1–D4)
- Dense card grid (auto-fill) for the recipe list; nothing for Groceries beyond the frame. Confirm with Seb before doing it.

## Not building
No calendar or week view; no card/table toggle; no icon-only menu; no change to the phone or tablet layouts; no new dependency (the script is plain JavaScript in `core/static/core/`).

## Validation
```bash
KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh ./scripts/checks.sh
```
- `tests/e2e/test_layout.py`: extend `SIZES` to 320, 360, 390, 414, 768, 1024, 1280, 1440 and 1920 px; keep the no-sideways-scroll assertion; add: at 1440 and 1920 px the content column width is below 1408 px plus gutters and the rail is to the right of the list on Stock and Plan; below 1024 px the rail is below the list.
- Before and after screenshots at 375 and 768 px of every touched page, compared (phone and tablet must be identical), attached to each PR. Check light and dark, EN and FR, and keyboard order.
- `docs/design-direction.md` checks: back link top left, one filled button per page, tokens instead of raw numbers.

## Risks
- **Stock list is long (40+ items):** the master list scrolls inside its column (sticky pane); needs a check with a large seeded stock.
- **French labels in a 430 px list row:** check wrapping of the badge and the "from" text.
- **Offline:** both `?item=` pages and the fragment must be cached like other pages; check how `sw.js` and `offline-prefetch.js` treat query strings before D3.
- **Script and history:** pushState entries must not break the existing back-link and `?back=` handling of the forms; test Use/Edit then Back.
