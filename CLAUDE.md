# KitchenHelper: instructions for coding agents

Read `docs/development.md` before changing code. It is short and holds the conventions.

Quick reference:

- Run every check: `./scripts/checks.sh` (ruff, mypy, bandit, Django checks, tests with 80% coverage).
- Business rules go in `services.py`, views stay thin, household pages use `HouseholdMemberRequiredMixin`.
- Write the test first, keep files under 800 lines, annotate every function signature.
- Never put secrets in code or logs. Configuration comes from `KH_*` environment variables.
- Every user-facing string is translated (English and French).
- Requirements live in `.claude/PRPs/prds/kitchenhelper.prd.md`; the current plan is in `.claude/PRPs/plans/`.
