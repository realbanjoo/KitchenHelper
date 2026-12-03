# Design direction (built)

Status: sections 3.1 to 3.5 are built. UX round 1 (see `.claude/PRPs/plans/kitchenhelper-ux-improvements.plan.md`): stock cards show Use and keep Move, Edit and Throw away under "More"; the grocery list has a sticky bar with a live "N of M ticked" count and Untick all; failed forms show one focusable summary linking to the fields; the menu closes on an outside tap or Escape; tools are one "I have this" toggle; history is grouped by day. Known gaps, left on purpose: the bar has five tabs and fits at 320 px only with small type; Tools and Members now sit under a "More" tab (Stock, Recipes, Plan, Groceries, More); the back link and Cancel do not remember list state (search text, stock place filter, chosen servings); the recipe form shows field errors inside the label instead of linked with `aria-describedby`; on phones the section tabs come before the page content in the keyboard order (the skip link jumps past them).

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

### 3.5 Desktop and tablet (today: a phone column in the middle of the screen)

Cause: `.container` and `.wrap` stop at `40rem` on every screen, and the section tabs are fixed to the bottom edge. Phones stay exactly as they are; the layout only grows at two breakpoints.

| Screen | Layout |
|---|---|
| Phone, under 48 rem | Unchanged: one column, tabs at the bottom |
| Tablet, 48 rem and up | Content width 56 rem. Section tabs move from the bottom bar to a row under the header (the same tabs, in the same order). Lists become two columns of cards |
| Desktop, 64 rem and up | Content width 72 rem. A left side menu (household name, Stock, Recipes, Plan, Groceries, More) replaces the tabs, 14 rem wide, sticky. Content area up to 56 rem beside it |

Per page on desktop:
- **Recipe list and stock:** cards in a 2 to 3 column grid, search and chips in one row.
- **Recipe page:** two columns. Left: ingredients and tools, sticky while you scroll, with the servings pill on top. Right: steps. Steps stay at most 65 characters wide so they are readable.
- **Recipe form:** the header fields (name, servings, times) in one row. Each ingredient is one line (ingredient, amount, "More"). Forms never stretch past 40 rem; inputs on a 1,200 px wide line are hard to use.
- **Header:** brand left, language and account right, nothing hidden in the menu any more (the "Households" link comes back out of the menu).
- **Pointer devices:** visible hover states, and keyboard focus rings stay as they are.

Implementation: three `@media (min-width: …)` blocks at the end of `app.css`, a `--content-width` token per breakpoint, and the `_tabs.html` markup unchanged (CSS moves it). No new JavaScript.

## 4. Suggested order

1. Tokens and the `.recipe-row` fix (small, safe, no visible change except the grey edges).
2. Back link and the merged action row on every page (the thing you noticed most).
3. Section cards on the recipe page.
4. Header and tab colours.
5. Press feedback, wrapping, numbers.
6. Tablet and desktop layout (3.5). It comes after the page shape, because the two-column recipe page builds on the section cards.

Each step keeps `./scripts/checks.sh` green and gets a screenshot pass at 390 px, 320 px, 768 px and 1280 px, light and dark.
