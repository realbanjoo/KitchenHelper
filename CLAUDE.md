# KitchenHelper: instructions for coding agents

Read `docs/development.md` before changing code. It is short and holds the conventions.

Quick reference:

- Run every check: `./scripts/checks.sh` (ruff, mypy, bandit, Django checks, tests with 80% coverage).
- Business rules go in `services.py`, views stay thin, household pages use `HouseholdMemberRequiredMixin`.
- Write the test first, keep files under 800 lines, annotate every function signature.
- Never put secrets in code or logs. Configuration comes from `KH_*` environment variables.
- Every user-facing string is translated (English and French).
- Requirements live in `.claude/PRPs/prds/kitchenhelper.prd.md`; the current plan is in `.claude/PRPs/plans/`.

## UI and UX work

For any change to templates or `core/static/core/app.css`, and for any request about how the app looks or feels:

- Read `docs/design-direction.md` first and follow it (one page shape, back link top left, one filled button per page, tokens instead of raw numbers).
- Use the ECC skills `frontend-design-direction`, `design-system` and `make-interfaces-feel-better` when designing or reviewing UI.
- Before finishing UI work, run `accessibility` (or the `a11y-architect` agent) and `click-path-audit`, and check the pages in the browser at 390 px, 320 px, 768 px and 1280 px, in light and dark.
- The `taste` skill is for video, not for this app.

