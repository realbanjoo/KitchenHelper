# Design direction (built)

Status: sections 3.1 to 3.5 are built. UX round 1 (see the UX improvements plan in git history at `7fce456`): stock rows keep Move, Edit and Throw away under "More"; the grocery list has a sticky bar with a live "N of M ticked" count and Untick all; failed forms show one focusable summary linking to the fields; the menu closes on an outside tap or Escape; tools are one "I have this" toggle; history is grouped by day. Known gaps, left on purpose: the bar has five tabs (Stock, Plan, Groceries, Recipes, More); Tools and Members sit under "More"; the back link and Cancel do not remember list state (search text, stock place filter, chosen servings); the recipe form shows on phones the section tabs come before the page content in the keyboard order (the skip link jumps past them).

Written with the `frontend-design-direction`, `design-system` and `make-interfaces-feel-better` skills.
The `taste` skill is about music videos and was not used beyond its rule: decide the direction first.

## 1. Direction

- **Purpose:** a household looks up, in a few seconds and with one thumb, what it has and what to cook.
- **Audience:** friends on a phone, in a kitchen, often with messy hands. Scanning beats reading.
- **Tone:** a warm kitchen notebook. Calm, paper-like, readable. Utilitarian, not a marketing site.
- **One memorable detail:** the serif headings on warm paper (already there) plus one steady page shape.
- **Constraints:** no framework, no external fonts, 320 px up to a wide desktop, EN/FR, light and dark (the phone's setting, or a choice in the menu), 44 px touch targets.

## 2. What is inconsistent today (found in the code)

| Problem | Where | Effect |
|---|---|---|
| "Back" lives in four places and has five names | Recipe detail: "All recipes" at the bottom (`recipes/detail.html:76`). Stock history: "Back to stock" at the bottom (`history.html:25`). Forms: "Cancel" last in the action row. Errors: "Back to the start" in the text | You hunt for the way back on every page |
| Two names for the same action row | `.actions` (forms) and `.page-actions` (pages), different margins | Spacing differs between pages |
| Undefined colour variable | `.recipe-row` uses `var(--border, #d8d8d8)`; `--border` does not exist, and that grey has 1.3:1 contrast on the paper | The recipe form is the only page with cool grey edges |
| `.button.quiet` has `padding-left: 0` | `app.css` buttons | Cancel is not aligned with the buttons beside it |
| Mixed radii: 8, 10, 12, 999 px | `.recipe-row` 8, inputs 10, cards 12, buttons and chips pill | Nested shapes do not match |
| Same heading style under three names | `.card-title`, `.stock-name`, `.invite-title` | Easy to drift apart |
| Everything green and heavy | Dark green header, green buttons, green active tab, green chips | No visual priority; the terracotta accent appears only as a 12 px dot |
| Recipe page is one long column | Headings on bare paper, no grouping | Hard to see where ingredients end and steps begin |

## 3. Proposed changes

### 3.1 One page shape, everywhere

```
[ ‹ Recipes ]                      <- back link: always the first thing, always top left
Sunday pancakes   [Mine]           <- h1 (+ badge)
10 min prep · 20 min cooking       <- one muted line
[ Edit recipe ]                    <- the ONE filled button of the page
┌ Ingredients ───────────────┐     <- each section is one card with its own heading
└────────────────────────────┘
┌ Tools ─────────────────────┐
└────────────────────────────┘
┌ Steps ─────────────────────┐
└────────────────────────────┘
Delete recipe                      <- destructive, text only, last
```

Rules:
1. Every page that is not a tab root starts with a back link `‹ <parent name>` in the same spot. Its label is the parent page's name (Recipes, Stock, Casa Dupont), never "Back".
2. "Cancel" stays as the last button of a form, and always takes you to the same place as the back link.
3. One filled (primary) button per page. Others are outlined. Destructive actions are text-only and last.
4. Sections are cards with their own heading, so the eye can jump between them.
5. Merge `.actions` and `.page-actions` into one component.

### 3.2 Colour

Keep the paper and ink. Change who gets which colour:

| Role | Now | Proposed |
|---|---|---|
| Header | Dark green block | Paper colour with a hairline underneath; the dot and the name stay as the brand mark. Lighter, and the page content becomes the focus |
| Primary action | Green fill | Unchanged (white on `#2f6b45` = 6.3:1) |
| Active tab and selected chip | Green fill or a 3 px top bar | Soft green tint `#e3efe6` with green text (7.0:1); dark mode `#1f3a2a` with `#8fd3aa` (7.1:1) |
| Attention (expiring, missing tool, errors) | Amber, red and a terracotta border mix | Terracotta `#b8452a` (5.0:1 on paper) for "needs you", the existing amber tint for "soon", red only for destructive |
| Card edges | `#e4d9c6` (1.4:1) | Keep for cards (shadow and space separate them), but fix the recipe rows to use `--line` |

### 3.2b Theming (System, Light, Dark)

- The menu holds two collapsed submenus with an icon each (a globe for Language, a palette for Theme; inline SVG from `core/_icon.html`). Opening one closes the other, and Escape closes the open submenu before the menu. A new setting or a new theme is one more button in the right submenu. Theme offers System (follow the phone), Light and Dark. The choice lives in the `kh_theme` cookie on the device: no account field, no migration. No cookie means System.
- `core/static/core/theme.js` runs in the `<head>` before the stylesheet and sets `data-theme` on `<html>`, so there is no flash. It runs on every load, which also corrects saved (offline) copies of pages that were saved under another theme. `core:set_theme` is the same choice as a plain form, for when JavaScript is off.
- The dark colours are written twice in `app.css`: under `@media (prefers-color-scheme: dark)` with `:root:not([data-theme="light"])`, and under `:root[data-theme="dark"]`. A test fails when the copies differ, so change both. Contrast tests cover light and dark.
- `offline.html` and `500.html` carry their own small colour rules and read the cookie inline.
- Left out on purpose: more palettes, accent colours, high contrast, per-account storage, the Django admin colours.

### 3.3 Tokens (the missing design system)

Add to `:root`: a spacing scale (`--space-1: 4px`, `2: 8px`, `3: 12px`, `4: 16px`, `6: 24px`, `8: 32px`), a type scale (`--text-sm .9rem`, `base 1rem`, `lg 1.15rem`, `xl 1.35rem`, `2xl 1.75rem`; the h1 drops from 2rem to 1.75rem on phones), radii (`--radius-s 8px`, `--radius 12px`, `--radius-pill 999px`) and `--primary-soft`, `--attention`. Then replace the raw numbers in `app.css`. Document them in a short `DESIGN.md`.

### 3.4 Small details that make it feel finished

| Principle | Before | After |
|---|---|---|
| Press feedback | Hover only (`brightness(1.08)`, useless on a phone) | `:active { transform: scale(0.97) }` on buttons, chips and cards, with reduced-motion off switch |
| Transition scope | `filter, border-color` | Add `transform, background-color`; still never `all` |
| Wrapping | Long recipe names break awkwardly | `text-wrap: balance` on h1, h2 and card titles; `text-wrap: pretty` on notes and steps |
| Numbers | Amounts and servings can shift as digits change | `font-variant-numeric: tabular-nums` on `.amount`, servings and stock amounts |
| Concentric radius | 8 px rows inside a 12 px card | Inner radius = outer radius − padding, or no inner border at all |
| Hit areas | Chips are 40 px high | 44 px |
| Recipe form | Five fields per ingredient on one tall row | Ingredient and amount side by side on one line; "More" stays collapsed |
| Servings control | Two buttons and a text, wraps on 320 px | One pill: `− 4 servings +`, one tap target each |

### 3.5 Desktop and tablet (built: the first version, see the desktop plan in git history)

`tests/e2e/test_layout.py` checks every page at 320 to 1920 px, including that no list is wider than its box, in English and French.

| Screen | Layout |
|---|---|
| Phone, under 48 rem | One column, tabs at the bottom |
| Tablet, 48 rem and up | Content width 56 rem, tabs in a row under the header, two columns of cards |
| Desktop, 64 rem and up | The header fills the screen. A side menu with an icon per tab, 13.5 rem, is joined to the left edge at full height; the page beside it is at most 88 rem wide. Recipe cards in a denser grid |
| Wide desktop, 80 rem and up | Stock and Plan add a right column ("Use soon") |

- **The list comes first (all sizes).** A list page opens with one line (title left, actions right), then the search field with one Filters button, then the list. The filter panel is closed on every screen and opens as a sheet from the bottom on a phone and as a drawer on the right from 48 rem. "Clear filters" sits next to the count. Styles: `core/static/core/lists.css`; the search field and button: `core/_table_toolbar.html` (the field belongs to the panel's form through `form="stock-filters"`); the panel: `core/_table_panel.html`. Without JavaScript the panel stays open above the table as a plain GET form.
- **"Use soon" is a strip** that scrolls sideways above the list, and a column beside it from 80 rem. It shows everything, with no "Show more". On the phone Stock page the recipe ideas are left out to keep the list high, and a "Recipe ideas" link leads to them on Plan.
- **Plan is a table with the same panel.** Columns: item (with its shortage, missing tool or covered line), kind (only when the list is not grouped by kind), portions, Cooked and Recipe with a "..." menu (Edit, Remove). A shortage names its first two foods and folds the rest under "Show N more". The panel (Kind and Status checkboxes with counts, Group by Kind, Status or None, Rows) and the Sort in the table header are GET parameters (`kind`, `status`, `q`, `group`, `sort`, `density`; see `plans/plan_filter.py`).
- **Groceries use the same table and panel, applied on a button.** One table per section (To buy by aisle or recipe, Running out, Tools) with the tick, an editable amount, and where and when, which shows once the row is ticked. The amount field must fit five digits on a phone. The panel (Show To buy, Running out, Tools; Group by Aisle or Recipe; Rows) is a GET form (`part`, `q`, `group`, `density`; see `groceries/grocery_filter.py`). It is applied with its "Show N items" button, never live, because the page holds a form with unsaved ticks (`data-manual-apply` in `stock-table.js`).
- **Stock is a table with place chips.** Columns: item, quantity with a − / + stepper, expiry, place, Use, and a "..." menu (Cook when it applies, Move, Edit, Throw away). Only expired and expiring-soon dates are coloured pills; other dates are grey text. The chips tick the Place boxes of the panel. The panel (Place, Expiry, Category checkboxes with counts, Group by Category, Place, Expiry or None, Rows) and Sort are GET parameters (`place`, `expiry`, `aisle`, `q`, `group`, `sort`, `density`; the old `where` still works). `core/static/core/stock-table.js` applies changes at once, swaps the table in place, sends the − / + forms with `fetch` and remembers the density. Anything a swap replaces needs an `id` to keep the keyboard focus. − uses the existing Use rule (earliest expiry first); + adds to the same line and logs an edit. The step per unit is `step_amount` in `catalog/measures.py`.
- **On a phone a stock row is one or two lines** (name, quantity, expiry, place). A tap opens it: − and +, Use, Cook, Move, Edit, Throw away; one row is open at a time. Known gap: with a keyboard, − / + and Use come before the row's toggle, because the columns keep the desktop order. Offline, a tap is saved by the service worker and the "Waiting" mark stays visible when the row closes.
- **Recipes are a tab** (as decided for Phase 5 in the PRD). Every tab has an icon on every screen: above the name on a phone, beside it from 48 rem.
- **Recipe list:** one compact row per recipe with the picture of the food it makes, its name and the total time. The picture stays small on purpose: many recipes share one, so large picture cards would say little.
- **Recipe page:** the picture and the name, the facts strip (preparation, cooking, keeps, number of ingredients) on every screen, under the name and beside it only from 80 rem, ingredients and tools left (sticky from 64 rem), numbered steps right.

## 4. Suggested order

1. Tokens and the `.recipe-row` fix (small, safe, no visible change except the grey edges).
2. Back link and the merged action row on every page (the thing you noticed most).
3. Section cards on the recipe page.
4. Header and tab colours.
5. Press feedback, wrapping, numbers.
6. Tablet and desktop layout (3.5). It comes after the page shape, because the two-column recipe page builds on the section cards.

Each step keeps `./scripts/checks.sh` green and gets a screenshot pass at 390 px, 320 px, 768 px and 1280 px, light and dark.

## UI/UX consistency review (PR 68)

Decisions from the review, so the next change follows them:

- A form with one lone submit button is full width on a phone and its own size from 48rem. Buttons in an `.actions` row are always inline. On a desktop, single-column forms sit in a card.
- Dates are written `11 Dec 2026` (`j M Y`) and times `20:03` everywhere the app formats them. Date inputs follow the browser.
- A recipe has "Ingredients" (not "Foods"), and its hero facts read "Preparation (min)", "Cooking (min)", "Keeps (days)".
- The focus ring is the brand green (a lighter green in dark mode), not browser blue.
- "Use soon" is a strip or a column, see section 3.5 (it used to fold after three items and two ideas).
- Every page below a tab or a list starts with a back link, including New household and Reset your password.
- Field errors are linked to their input with `aria-describedby` (Django adds it, and the error list carries the matching id). A test covers the recipe form. The shared "expires …: …" line is one translatable string, so French can put a space before the colon.


## 4. Frosted Clay (replaced by section 5)

Kept for the colours, the themes, the heading font and the food icons, which still apply. The gradient page, the glass, the clay shadows and the card motion are gone.

Chosen from the round 2 exploration (Frosted Clay, with Dark Clay Night as its dark theme). It replaces the warm paper and green of sections 1 to 3.

- **Light:** lilac to sky gradient page, translucent white cards, violet primary `#5b3df5` (white on it about 6:1), terracotta `#b33b0a` for "needs you". **Dark:** navy `#131938`, solid-looking cards, amber primary `#ffb86b` with dark text `#2b1600`. System, Light and Dark still work as in 3.2b, and both dark copies in `app.css` plus the stand-alone `offline.html` and `500.html` carry the same values.
- **Clay:** large radii (`--radius` 24px) and a two-sided shadow token. **Glass:** the `--surface-glass` colour and `backdrop-filter` are used only inside `@supports`, so a browser without blur shows the solid `--surface`. Glass colours are at least 70% opaque, and text always sits on them.
- **Motion:** cards rise in with a small spring, hover lifts. All of it is inside `prefers-reduced-motion: no-preference`.
- **Type:** the heading font is the system rounded face (`ui-rounded`), so there is still no external font.
- **Food icons:** every food has a picture on Stock, Use soon, Groceries (including your own items) and recipe ingredients. See "Food icons" in `docs/development.md`. Icons are decorative (`alt=""`): the name is always printed next to them.

## 5. White lists on a pale page (current look)

From the design proposal in PR 85. It keeps the colours, themes, font and food icons of section 4 and drops the effects, so that the content is what stands out.

- **Flat.** White surfaces (`--surface`) on a plain pale page (`--paper`), separated by thin lines (`--line`). No gradient, no glass, no rising cards. `--shadow` is a hairline; `--shadow-raised` is only for what floats (menus, the filter sheet).
- **Smaller radii:** `--radius` 16 px, `--radius-m` 12 px, `--radius-s` 10 px.
- **Colour means something.** Orange and red pills are only for expiring soon and expired. One filled button per page; the actions in a row are plain text.
- **Form fields** have their own edge colour, `--field`, at least 3:1 against the surface (a test checks it), because `--line` is too light to show where a field is.
- **Recipe page:** the sections are plain, without a card around each.
- **Stand-alone pages:** `offline.html` and `500.html` carry the same page colour by hand; change them with `--paper`, together with `theme-color` in `core/base.html`.
