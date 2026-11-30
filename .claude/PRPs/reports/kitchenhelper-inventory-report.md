# Implementation Report: Inventory (Phase 2)

## Summary
A new `inventory` app lets a household record what it has: ingredient stock in the three measure types (weight or volume, whole items, levels), custom "not in catalog" items, and dishes counted in portions, each line with a place and an expiry date. Adding stock is pre-filled from the catalog defaults and confirmed in one tap; using, moving (with splitting) and discarding are logged, and a history page shows it. The household also keeps a tool list (catalog and custom). Pages are phone-first, bilingual, and tied together by a Stock / Tools / Members tab bar.

## Assessment vs Reality

| Metric | Predicted (Plan) | Actual |
|---|---|---|
| Complexity | Large | Large |
| Confidence | 8/10 | 8/10: the pieces reused Phase 1 patterns; review found 4 real bugs, none structural |
| Files | about 36 | 26 files in `inventory/` (code, templates, migration), 13 test files, plus edits to `households/`, `core/`, `docs/`, French strings |

## Tasks Completed

| # | Task | Status | Notes |
|---|---|---|---|
| 1 | App skeleton | Done | |
| 2-3 | Display, expiry, suggestions | Done | `inventory/defaults.py`; `is_default` added for the "accepted default" metric |
| 4 | Search | Done | Accent- and language-insensitive; water never offered |
| 5 | Models and migration | Done | Five models with database constraints |
| 6 | Access rule | Done | `households.services.require_member_or_admin` |
| 7-8 | Stock rules | Done | `services.py` (in) and `removal.py` (out), split from one file to stay small |
| 9 | Stock queries | Done | One query for the list; history rows |
| 10 | Forms | Done | French decimal comma |
| 11-13 | Stock, add, edit, use, move, discard pages | Done | |
| 14 | Expiry wording and styling | Done | Contrast guard extended to the new chips, both themes |
| 15 | Household list opens Stock | Done | |
| 16-18 | Custom items, dishes, history | Done | |
| 19 | Hardening | Done | Replaced by the code and security review at the end |
| 20-21 | Tool list | Done | |
| 22-23 | Tab bar | Done | Bottom bar on every household page |
| 24 | Admin | Done | History is read-only |
| 25 | French and docs | Done | 70+ new strings |
| 26 | Browser journey | Done | Phone width; no sideways scroll at 320 px |
| 27 | Validation, review, report | Done | This report |

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static analysis | Pass | ruff, ruff format, mypy (strict on `inventory.*`), bandit, `makemigrations --check` |
| Tests | Pass | 653 tests, 96% coverage (gate 80%) |
| Browser | Pass | 2 journeys (first run; inventory at phone width) |
| Visual check | Done | Screenshots at 390 px in light and dark |
| Review | Done | Code review and security review; findings below |

## Review findings and what was done
- **Code review** (all fixed, with tests): the "not that much left" message showed `1E+2` for round amounts; `?known=²` crashed with a 500; row locking would fail on PostgreSQL (`FOR UPDATE` on outer-joined tables), now `select_for_update(of=("self",))`; using a level item already at "out" wrote a pointless history entry, now "It is already out."
- **Security review** (no critical or high): isolation, CSRF, XSS and logging were verified clean. Two medium items fixed: server-side name and note length limits, and per-household caps (2,000 stock lines, 500 custom items, 200 custom tools); the search text is cut at 100 characters.
- **Not done on purpose:** per-user rate limiting on the create pages. The group is small and trusted, and the caps bound the damage; revisit if the app is opened up.

## Deviations from Plan
- **Earliest-expiry-first use across lines (`use_ingredient_stock`) was not built.** Nothing in Phase 2 calls it (the Used page works on one line); Phase 4 (cooking) needs it and will add it. Decision D3 is therefore only partly delivered.
- **Files beyond the plan's list:** `removal.py`, `queries.py`, `entry_views.py`, `tool_views.py`, `tests/e2e/conftest.py` (shared browser fixtures), to keep files small.
- **mypy:** `inventory.admin` is exempt from `disallow_any_generics` because `ModelAdmin` cannot be subscripted at runtime.
- **Tests first:** followed throughout, but some small steps wrote the test and the code in one go, so a failing run was not recorded for every test.

## Not verified
- **PostgreSQL:** the row-lock fix follows how PostgreSQL treats outer joins but was not run on PostgreSQL (the project defaults to SQLite).
- **A real phone:** layouts were checked in headless Chromium at 320 and 390 px only.

## Next Steps
- [ ] Open a pull request and try it on a Preview server (add, use, move, discard; French; dark mode)
- [ ] Phase 3 (Recipes) can run next; Phase 4 adds recipe-driven subtraction and the earliest-expiry-first rule
