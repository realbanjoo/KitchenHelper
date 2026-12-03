# Plan: UX improvements round 2

## Summary
A read-only UX review of templates, CSS and JS (code reading only; no browser pass yet) found 20 friction points after the first design-direction pass. This plan groups them into four releasable slices: quick wins, accessibility, faster shopping flows, and product-decision items. All work follows `docs/design-direction.md` (one page shape, one filled button, tokens only) and CLAUDE.md UI rules.

## User Story
As someone using the app on a phone in a kitchen or a shop, I want the common action to be one tap and every error or waiting state to be clear, so that I can use it with messy hands and without reading.

## Problem → Solution
Five equal buttons per stock card, a commit button buried under a long grocery list, errors not linked to fields → one primary action per card, a sticky counter bar, linked errors everywhere.

## Metadata
- **Complexity**: Large
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md` (UX polish; P10 needs a PRD decision)
- **Estimated Files**: ~35 (templates, `app.css`, `ui.js`, forms, tests, `locale/fr`)

## Interaction Changes
| Touchpoint | Before | After |
|---|---|---|
| Stock card (`inventory/templates/inventory/stock.html:35-40`) | Use, Cook with this, Move, Edit, Throw away side by side | Use (+ Cook with this when relevant); Move, Edit, Throw away in a "More" `<details>` |
| Grocery commit (`groceries/templates/groceries/list.html:63-66`) | Button below all rows | Sticky bar: "Add 3 ticked items to stock", "3 of 12 ticked" (`role="status"`), Tick all / Untick all |
| Field errors (`recipes/form.html:19,30,31,45`, `inventory/form_page.html:14`, `plans/entry_form.html:13`, `plans/cook.html:21,29,46-64`) | `{{ field.errors }}` inside `<label>` | Shared field partial: label, input with `aria-describedby` + `aria-invalid`, error list under it |
| Form error banner | `role="alert"` only | Focused summary with links to fields (pattern already in `groceries/list.html:21`) |
| Add to stock (`add_search.html`, `inventory/views.py:189-190`) | Search → tap → form → back to stock, per item | After saving: "Added 500 g Flour", stay in search with "Add another"; recent foods shown when query empty |
| Catalog recipe detail (`recipes/detail.html:18-34`) | Filled "Copy to my recipes" | Filled "Plan this", Copy secondary |
| Cook form (`plans/cook.html:21-22`) | "Mark as cooked" sometimes only recalculates | Explicit "Recalculate"; "Mark as cooked" always saves |

---

## Slices

### Slice 1 — Quick wins (all S; one PR)
| # | Change | Where | Test |
|---|---|---|---|
| P1 | Stock actions: Use only, rest under "More" | `stock.html:35-40` | markup/label assertions |
| P2 | Sticky grocery commit bar with live count | `list.html:63-66`, `app.css`, `ui.js:37-69` | markup + JS |
| P3 | "N of M ticked" status, Untick all | `list.html:14`, `ui.js:55-59` | markup + JS |
| P6 | Focused error summary with field links | `form_page.html:12`, `entry_form.html:11`, `form.html:11-16`, `cook.html:14-19`, `add_search.html:5` | failing-POST tests |
| P8 | Recent foods on empty search; "not in the list" only when no match | `add_search.html:10-29` | view tests |
| P12 | "Plan this" is the filled button for catalog recipes | `detail.html:18-34` | view test |
| P16 | History grouped by day, kind as badge | `history.html:12`, `stock.html:29` | view test |
| P18 | First-run empty states (groceries with empty plan, recipes, tools) | `list.html:8-12`, `recipes/list.html:30-33`, `tools.html` | view tests |
| P19 | Tools as "I have this" checkbox/toggle, neutral "Not owned" | `tools.html:14-27` | view test |
| P20 | Menu closes on outside click and Escape | `base.html:19-23`, `ui.js` | e2e |

### Slice 2 — Accessibility (M)
- **P5** shared field partial (`core/templates/core/_field.html`) used by every form; assert `aria-invalid`/`aria-describedby` on a failing POST per form. Removes the known gap in `design-direction.md`.
- **P11** tab bar after `<main>` in DOM (`base.html:49-51`), placed with CSS; DOM-order test. Alternative if risky: second skip link.
- **P4** offline Save: queue instead of disabling (`ui.js:63-66`, `list.html:66`); at minimum `aria-describedby` to the note.
- **P14** carry `?q=`/`?scope=` through Cancel and back links; `beforeunload` guard on dirty forms (`recipes/form.html:62-66`).
- Run the `accessibility` skill and `a11y-architect` agent, then `click-path-audit`; verify contrast of the 0.78rem tab type (`app.css:323`) and `--muted: #6b5d4f` (`app.css:9`), which the review could not check.

### Slice 3 — Faster flows (M)
- **P7** add-another flow online (match `_add_picker.html`).
- **P13** explicit Recalculate button in cook form.
- **P15** JS "Add a food" row cloning in the recipe form (server fallback unchanged; rename fallback button "Save and add rows").
- **P9** delete confirmation shows entry title and grocery effect; success message offers "Add it back".
- **P17** shared query helper so place/use filters combine; visible "Clear".

### Slice 4 — Needs a decision first
- **P10** Plan has no week structure (page is titled "Plan the week"). Options: optional day field with Today/Tomorrow/Later groups, or leave flat and retitle. Ask the user; check the PRD. Not built until decided.

## NOT Building
- No redesign of colours or type (done in design-direction §3.2–3.3).
- No new dependencies or JS framework.
- No week planner until P10 is decided.

## Step-by-Step Tasks (per slice)
1. Write failing tests (view/markup; e2e for JS behaviour in `tests/e2e/`).
2. Implement in templates, `app.css` (tokens only, no raw numbers), `ui.js`.
3. Add every new string to `locale/fr` (`makemessages -l fr --no-obsolete --no-location`, fill, clear `fuzzy`/`previous_msgid`, `compilemessages`).
4. If static files changed, bump the service worker cache version.
5. Browser check at 320, 390, 768, 1280 px, light and dark; run `accessibility` and `click-path-audit`.

## Validation Commands
```bash
KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh ./scripts/checks.sh
```
EXPECT: all checks pass, coverage ≥ 80%, e2e green.

## Acceptance Criteria
- [ ] Each slice merged separately and green
- [ ] Every failing form POST exposes linked errors (`aria-describedby`, `aria-invalid`)
- [ ] Browser checks done and reported honestly (current code-only review did not run them)
- [ ] One filled button per page remains true

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Sticky bar covers content or tab bar on 320 px | M | M | Test at 320 px; offset by tab bar height |
| Tabs-after-main breaks tablet layout | M | M | CSS order only; verify 768/1280 |
| Findings came from reading code, not use | M | L | Browser pass per slice before merge |

## Notes
Quick wins first: P1, P2, P6, P8, P12, P16, P18, P19, P20. Biggest accessibility value: P5, P6, P11. Do the structure plan's Phase A before Slice 2, since the shared field partial and `HouseholdPageView` overlap.
