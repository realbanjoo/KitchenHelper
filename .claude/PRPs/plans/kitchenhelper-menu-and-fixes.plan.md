# Plan: Landing page, remove "Add a dish", menu submenus, catalog repository

## Summary
Four fixes from a round of use: (1) opening or creating a household lands on the Stock tab, not on the members page; (2) the separate "Add a dish" screen goes, and "Add food" takes over its job; (3) Language and Theme become two submenus with an icon each; (4) the dedicated catalog repository is out of date, which is why the app refuses it.

## User Story
As a household member on my phone, I want to land on Stock, add food in one place, find Language and Theme under tidy icons, and load the shared catalog, so that I reach what I need without detours.

## Problem → Solution
- Create, join and "Open the household" go to `households:detail`, which is the members page → they go to `inventory:stock`.
- Two ways to add something not in the list ("Add food that is not in the list" and "Add a dish") → one.
- Menu shows two flat button groups (2 languages + 3 themes), growing with every addition → two collapsed submenus with icons.
- `realbanjoo/kitchen-catalog/foods.csv` has no `essential` column; the app requires every column and rejects an old-format file → update the file.

## Metadata
- **Complexity**: Medium
- **Source PRD**: N/A
- **PRD Phase**: N/A
- **Estimated Files**: about 16 in KitchenHelper, 1 in the catalog repository

---

## Findings (verified in the code and the repositories)

| # | Finding | Evidence |
|---|---|---|
| 1 | `households:detail` renders `households/detail.html` with `active_tab="more"`: it is the members page. The household list already links to Stock. These still go to the members page: create (`households/views.py:66`), join as signed-in (`:250`), join as new user (`:272`), the "Open the household" button (`join.html:9`), a failed leave (`:200`). "Sometimes when opening" = arriving through an invitation link. | `households/views.py`, `households/templates/households/join.html:9`. The offline table comment "redirects to a tab" (`core/offline.py:37`) is out of date. |
| 2 | The dish screen is `DishAddView` (`inventory/entry_views.py:94-`), `DishForm`, `dish_form.html`, route `add_dish`, and a button in `add_search.html:38`. The service `add_dish` is used by cooking (leftovers) and must stay. **"Add food that is not in the list" cannot make a dish today: its "Measured" list has weight, volume, whole items and by feel, but no portions.** Removing the screen alone would end hand-entered ready meals. | `inventory/forms.py:28-33`, `tests/inventory/test_more_views.py` |
| 3 | The catalog repository's `foods.csv` has 10 columns; the app and `starter-catalog/foods.csv` have 11 (`essential` added in #42). Recipes, steps, tools and ingredient files are byte-identical. Same 128 foods, same values. `catalog/csv_io.py:28-38` makes every column required, and "an old-format file is rejected, not read". Last commit in the catalog repository is `e5ac123`. | diff of both repositories |
| 4 | I could not run the real seeding against the private repository (no token here), so "this is the reason you cannot use the catalog" is the strongest explanation, not a reproduced error. | |

---

## UX Design

### Before
```
Menu ▾                        Add to stock
┌──────────────────┐          [search]
│ Change password  │          [ Add food that is not in the list ]
│ Language         │          [ Add a dish ]
│ English ✓        │
│ Français         │          Invitation link / create household
│ Theme            │            └─► members page
│ System ✓         │
│ Light            │
│ Dark             │
│ Sign out         │
└──────────────────┘
```

### After
```
Menu ▾                        Add to stock
┌──────────────────┐          [search]
│ Change password  │          [ Add food that is not in the list ]
│ 🌐 Language   ▸  │            (can now be "Portions": ready meals)
│ 🎨 Theme      ▸  │
│ Sign out         │          Invitation link / create household
└──────────────────┘            └─► Stock
tap Language ▸
│ 🌐 Language   ▾  │
│   English ✓      │
│   Français       │
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Create household | Members page | Stock tab, "Household created." message | Empty stock shows its own empty state |
| Invitation link, join | Members page | Stock tab | Welcome message kept |
| "Open the household" (join page) | Members | Stock | |
| Add to stock page | Two secondary buttons | One: "Add food that is not in the list" | |
| Add food form, "Measured" | 4 choices | 5: adds "Portions (ready meals, leftovers)" | Keeps hand-entered dishes possible |
| Old dish URL | Worked | 404 | No prod yet: no redirect kept |
| Menu | Flat groups | Two submenus, one icon each | Opening one closes the other |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `core/templates/base.html` | 1-75 | The menu markup to restructure |
| P0 | `core/static/core/app.css` | 108-200 (menu), `.menu-*` | Menu styles; the `max-height` scroll fix from the theme work |
| P0 | `core/static/core/ui.js` | 60-80 | Outside-click and Escape handling of the menu |
| P0 | `core/static/core/theme.js` | all | Buttons are found by `[data-theme-choice]`; keep them working in a closed submenu |
| P0 | `households/views.py` | 55-70, 160-175, 195-205, 240-275 | Redirects to change |
| P0 | `inventory/entry_views.py` | 90-200 | Dish view to delete (check what other classes there use) |
| P1 | `inventory/forms.py` | 28-33, 150-177 | `TYPE_CHOICES`, `DishForm`, `FoodForm` |
| P1 | `inventory/services.py` | 225-260, 318-343 | `add_dish` (kept) and `add_food` (must accept portions) |
| P1 | `catalog/csv_io.py` | 28-40, 215-250 | Required columns |
| P1 | `tests/inventory/test_more_views.py`, `test_tabs.py`, `tests/households/test_views.py`, `tests/e2e/test_keyboard.py`, `test_first_run.py`, `test_theme.py` | referenced lines | Tests that change |
| P2 | `docs/design-direction.md` §3.2b, `docs/operations.md` "catalog repository" | | Docs to update |

## External Documentation
No external research needed. Nested `<details>` is plain HTML; icons are inline SVG with `currentColor` (no external font or request, per the design constraints).

---

## Patterns to Mirror

### MENU_ITEM_FORM
```html
<!-- SOURCE: core/templates/base.html (language and theme forms) -->
<form action="{% url 'core:set_language' %}" method="post" class="inline-form lang-form" role="group" aria-labelledby="menu-language-label">
```

### MENU_CLOSE
```javascript
// SOURCE: core/static/core/ui.js:67-78
document.querySelectorAll('details.menu').forEach(function (menu) { ... Escape closes and focuses summary ... });
```

### REDIRECT
```python
# SOURCE: households/views.py:66
return redirect("households:detail", household_id=household.pk)
```

### VIEW_TEST
```python
# SOURCE: tests/households/test_views.py:39
return reverse("households:detail", kwargs={"household_id": household.pk})
```

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `households/views.py` | UPDATE | Create and join redirect to `inventory:stock` |
| `households/templates/households/join.html` | UPDATE | "Open the household" goes to Stock |
| `core/offline.py` | UPDATE | Fix the stale comment on `households:detail`; drop `inventory:add_dish` from the table |
| `inventory/entry_views.py` | UPDATE | Delete `DishAddView` and unused imports/constants |
| `inventory/forms.py` | UPDATE | Delete `DishForm`; add portions to the Add-food choices |
| `inventory/urls.py` | UPDATE | Remove `add_dish` route |
| `inventory/templates/inventory/dish_form.html` | DELETE | |
| `inventory/templates/inventory/add_search.html` | UPDATE | One button |
| `core/templates/base.html` | UPDATE | Two submenus, icons |
| `core/templates/core/_icon.html` | CREATE | Inline SVG icons by name (`globe`, `palette`) |
| `core/static/core/app.css` | UPDATE | Submenu styles (summary row, indent, caret, icon sizing) |
| `core/static/core/ui.js` | UPDATE | Opening one submenu closes the other; Escape closes the open submenu first |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | "Portions (ready meals, leftovers)"; remove strings that no longer exist only if the translation test requires it |
| tests (see tasks) | UPDATE | |
| `docs/design-direction.md`, `docs/operations.md` | UPDATE | Menu structure; catalog file format reminder |
| `realbanjoo/kitchen-catalog/foods.csv` | UPDATE (other repository) | Add the `essential` column |

## NOT Building
- No redirect from the old dish URL, no "last visited tab" memory.
- No change to cooking leftovers or the `add_dish` service.
- No new themes or languages (only the submenu structure that allows them).
- No icon library; two inline SVGs.
- No catalog auto-migration of old-format files.
- No change to the members page itself (still under More → Members).

---

## Step-by-Step Tasks

### Task 0: Branch
- `git fetch origin && git checkout -b claude/menu-and-fixes origin/main` (theme PR #54 is already in `main`).
- **VALIDATE**: `./scripts/checks.sh` green first.

### Task 1: Tests first — landing page (RED)
- **IMPLEMENT** in `tests/households/test_views.py`: creating a household redirects to the stock URL; joining as a signed-in person and as a new person redirect to the stock URL; the join page's "Open the household" link points at stock; the members page is still reachable at `households:detail` and from More.
- **VALIDATE**: new tests fail for the right reason.

### Task 2: Landing page
- **IMPLEMENT**: replace the redirect targets at `households/views.py:66, 250, 272` with `redirect("inventory:stock", household_id=...)` / `reverse("inventory:stock", kwargs=...)`; update `join.html:9`. Keep `:171` and `:200` (member actions and a failed leave stay on the members page).
- **GOTCHA**: `core/offline.py:37` comment says detail "redirects to a tab": make it say "the members page (under More)". The offline route table test enforces an entry per route.
- **VALIDATE**: Task 1 tests pass; e2e first-run and keyboard tests that follow "create household" still pass (update any that expected the members page).

### Task 3: Tests first — remove the dish screen, portions in Add food (RED)
- **IMPLEMENT**: in `tests/inventory/test_more_views.py` delete the tests that open `add_dish` (lines about the screen: 24-30 link, 82-140, 231) and add: the search page has exactly one "not in the list" link and no "Add a dish"; `reverse("inventory:add_dish")` raises `NoReverseMatch`; Add food accepts `measure_type=portions` and the new food adds to stock with a "portions" unit; `test_tabs.py` drops the `add_dish` row; `test_forms.py` drops `DishForm` tests and gains "the choices include portions".
- **VALIDATE**: fail first.

### Task 4: Remove the dish screen, add portions
- **IMPLEMENT**: delete `DishAddView`, `DishForm`, the route, `dish_form.html`, the button; add `(MeasureType.PORTIONS.value, _("Portions (ready meals, leftovers)"))` to `TYPE_CHOICES`; confirm `UNIT_FOR[MeasureType.PORTIONS]` exists and the amount form for a portions food reads "portions"; remove now-unused imports, `KNOWN_DISH_LIMIT`, `suggest_dish` if nothing else uses it (grep first).
- **GOTCHA**: `inventory.services.add_dish` is used by `plans` (cooking) and the tests: keep it. If it is the only user of `suggest_dish`, keep that too. Update `tests/e2e/test_keyboard.py:106-111` (the "A dish: Enter adds it" step) to use "Add food that is not in the list" with Portions.
- **VALIDATE**: Task 3 tests pass; `uv run python manage.py check`; ruff/mypy (dead code and imports).

### Task 5: Tests first — submenus (RED)
- **IMPLEMENT** in `tests/core/test_frontend.py` / `test_theme.py`: the menu has two `details.submenu` elements named "Language" and "Theme", each with an inline SVG marked `aria-hidden="true"`; the buttons are inside the matching submenu; the current language/theme stays marked (`aria-current` / `aria-pressed`); French labels render. E2E (`tests/e2e/test_theme.py`): `choose()` opens the menu then the Theme submenu; opening Language closes Theme; Escape closes the submenu first, then the menu, returning focus to the right summary; at 320 px and in landscape the open menu with a submenu open still fits or scrolls; after choosing a theme the submenu stays open; after choosing a language the page reloads with the menu closed.
- **VALIDATE**: fail first.

### Task 6: Submenus
- **IMPLEMENT**:
  - `base.html`: inside `.menu-panel`, replace each label+form with `<details class="submenu">` whose `<summary class="menu-item">` holds the icon, the label and a caret; the existing form goes inside unchanged (same `role="group"`, same `data-theme-choice` buttons, same status line).
  - `core/templates/core/_icon.html`: `{% if name == "globe" %}<svg …>{% elif name == "palette" %}…{% endif %}`, 20 px, `fill="none" stroke="currentColor"`, `aria-hidden="true" focusable="false"`.
  - CSS: summary uses the menu item look (44 px, flex, gap), caret rotates when `[open]`, the submenu list is indented by `--space-4`; no raw numbers, tokens only; `.menu-panel` keeps its scroll cap.
  - `ui.js`: `toggle` listener on submenus closes the other one; Escape closes an open submenu and focuses its summary before closing the whole menu; the existing outside-click close still applies.
- **GOTCHA**: `details` inside `details` is valid. The summary is not a button element, so give it the same `list-style: none` and `::-webkit-details-marker` rules as `.menu summary`; mind that `.menu summary` selectors (`max-width: 9rem`, `min-height`) also match nested summaries: scope them to `.menu > summary`. Theme.js uses `button.form` and `[data-theme-choice]`: unaffected. Language `lang="fr"` attributes stay on the buttons.
- **VALIDATE**: Task 5 tests pass; screenshots at 390, 320, 768, 1280 px, light and dark, French and English, with a submenu open.

### Task 7: French and docs
- **IMPLEMENT**: add "Portions (ready meals, leftovers)" → "Portions (plats cuisinés, restes)" to the `.po` by hand (never `makemessages`); update `docs/design-direction.md` (§3.2b: submenus, icons, "more themes can be added to the list") and `docs/operations.md` (a sentence: the catalog files must be in the current format; `starter-catalog/` is the reference and its `foods.csv` has the `essential` column).
- **VALIDATE**: `uv run pytest tests/core/test_translations.py -q`.

### Task 8: Catalog repository (outside this repository; confirm first)
- **ACTION**: in `/home/user/kitchen-catalog`, branch `update-foods-format`, copy `starter-catalog/foods.csv` over `foods.csv` (the other five files are already identical), commit and push the branch. **Ask the user before pushing or opening a PR there**, it is a separate private repository.
- **VALIDATE**: with the catalog folder as source (`KH_CATALOG_DIR=/home/user/kitchen-catalog uv run python manage.py <seed command>` or the same code path in a Python shell against a test database): before the change it is rejected naming `essential`; after it seeds 128 foods, 14 recipes. Add a test in `tests/catalog/test_starter_catalog.py` only if none already asserts that the starter files load with the current `FOOD_COLUMNS` (check first).
- **GOTCHA**: `essential` values: copy as they are in the starter file (102 true, 26 false); do not guess.

### Task 9: Review and audits
- Run `code-reviewer`, `a11y-architect` (nested details, focus, Escape, names with the icons hidden), `click-path-audit` (submenu open/close, language reload, theme in place, create/join landing), then `./scripts/checks.sh` and `uv run pytest -m e2e -q`.

---

## Testing Strategy

| Test | Input | Expected | Edge? |
|---|---|---|---|
| Create household | POST | 302 to stock | |
| Join signed in / new user | token | 302 to stock | yes |
| Members page | GET detail | 200, still lists members | |
| Old dish URL | reverse | NoReverseMatch / 404 | yes |
| Add food, portions | POST measure portions | food created, stock line in portions | yes |
| Submenus render | GET page | 2 `details.submenu`, icons hidden from AT | |
| Open one closes other | click | one open | |
| Escape order | key | submenu, then menu | yes |
| Theme choice in submenu | click | applies, status line, submenu stays open | |
| Catalog files | seed | 128 foods, 14 recipes, no format error | |

### Edge Cases Checklist
- [ ] Household with an empty stock: Stock empty state shown with the success message
- [ ] A person already a member opening an invitation link
- [ ] Admin viewing a household they are not in (list → detail stays)
- [ ] Menu at 320 px and landscape with a submenu open
- [ ] Keyboard: Tab order, Enter on a summary, Escape
- [ ] French: labels fit next to icons

---

## Validation Commands
```bash
./scripts/checks.sh                 # EXPECT: all pass, coverage ≥ 80%
uv run pytest -m e2e -q             # EXPECT: all pass
```
Manual: screenshots at 390, 320, 768, 1280 px, light and dark, EN and FR, one with Language open and one with Theme open.

## Acceptance Criteria
- [ ] Creating a household and opening an invitation land on Stock
- [ ] No "Add a dish" screen, button, route or form; hand-entered ready meals still possible through Add food (Portions); cooking leftovers unchanged
- [ ] Language and Theme are submenus with icons; everything that worked still works (language switch, theme in place, offline, no-JS form)
- [ ] The catalog repository file is in the current format (after the user agrees to the push) and the app seeds from it
- [ ] Checks, e2e, reviews, audits done; unverified items reported honestly

## Completion Checklist
- [ ] Follows existing patterns; every function annotated; files under 800 lines (`entry_views.py` shrinks)
- [ ] Strings in EN and FR
- [ ] Docs updated

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Dropping the dish screen loses hand-entered ready meals | Medium | A real feature gap | Portions added to Add food (Task 4); flagged to the user |
| The catalog failure has another cause | Medium | "Cannot use catalog" persists | Test with the real files before and after; ask for the exact message if it still fails |
| Nested summary inherits `.menu summary` rules | High | Broken layout | Scope selectors to `.menu > summary` (Task 6 gotcha) |
| Escape/outside-click logic regresses | Medium | Menu stuck open | E2E for each path |
| Pushing to the catalog repository | Low | Outward-facing change | Ask first; use a branch, not `main` |

## Notes
- Decisions made without asking: land on Stock everywhere a household is entered (not "last visited tab"); add Portions to Add food rather than lose the feature; submenus are accordions (one open at a time).
- Open question for the user: does the catalog show a specific error when loaded? If it is anything other than a missing `essential` column, this plan's Task 8 will not fix it.
