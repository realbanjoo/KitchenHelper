# Plan: All remaining points

## Summary
`/prp-plan all points` read as: gather every point still open in the PRD, the two open plans and the phase reports, and order them into releasable slices. Both open plans (structure hardening A–F, UX rounds 1–3) are merged (#43, #50–#55), so they should move to `plans/completed/` once their leftovers below are checked. Nothing here is built yet.

## Metadata
- **Complexity**: Large (7 slices, one PR each)
- **Source PRD**: `docs/prp/prds/kitchenhelper.prd.md` (Open Questions, phases 3, 7, 9)
- **Method**: items marked *verify* are from plans or reports whose merged state was not re-checked line by line; confirm in code before starting.

## Slices

### S1. Close the books (S, docs only)
- Verify UX plan leftovers against `main`: P10 (decided: PRD line 341 says no weeks, so only retitle if "Plan the week" still appears; grep found none), P11 tab bar after `<main>`, P17 combined filters with "Clear", P9 delete confirmation text. Do anything missing in S3.
- Move `kitchenhelper-structure-hardening`, `kitchenhelper-ux-improvements`, `-catalog-curation` (PRD row 8) and `-no-planned-buy` (row 6c) plans to `completed/`; fix PRD links.
- Resolve PRD Open Questions that the decisions log already answers (meal types, level steps, one-line plan, custom units); leave the rest.

### S2. Verification debt (M, no features)
Honest checks that earlier reports skipped:
- Real phone run of offline mode (phase 9: "not yet verified on a real phone"), including a refused-then-retried change.
- Axe scan, screen-reader pass and `click-path-audit` on all pages (theming and menu reports); screenshots at 320/390/768/1280 px, light and dark, for pages other than Stock.
- Real seeding from the private catalog repository and conversion of the external catalog repo to the `foods.csv` format (F1.4b).
- PostgreSQL run of the migrations and test suite (SQLite only so far).
- French wording check of "Food/Aliment" on every screen; confirm the 3-day "expiring soon" value with the household.
- Confirm CI, Docker image and the private-repo fetch on a real machine.

### S3. UX leftovers (M)
Any of P9, P11, P14, P15, P17 found missing in S1. Same rules as the UX plan: tests first, tokens only, strings in `locale/fr`, bump the service worker cache version.

### S4. Hardening deferred in phase 1 (M)
- Content Security Policy (start report-only, then enforce; inline theme script needs a nonce or hash).
- Shared rate-limit cache across workers (database or file-backed instead of per-process memory).
- Optional per-user rate limit on create pages if the instance is opened beyond friends.

### S5. Workbook import/export (L, security-sensitive)
Phase 3 checkpoint H: one `.xlsx` with Ingredients(Foods), Recipes, Lines, Steps, Tools sheets; read-only parse with size limits and `defusedxml`; formulas never evaluated; imports create household items only. Resolve first: also offer CSV for users? (PRD open question.) Own ADR-style note in the plan before coding.

### S6. Phase 7 optional items (M each, decide first)
- Scheduled push of the catalog export to a private Git repository (deferred).
- Barcode scanning via Open Food Facts (Could; server-side lookup, attribution; mostly branded products).
- Household measures per ingredient (spoon, cup, pot) with grams/ml source; PRD asks "v1 or later".

### S7. Product questions for Seb (decisions, no code)
1. Should optional tools appear on the grocery list, or required only (proposal: required only)?
2. Is one "keeps" default per recipe enough for prepared meals?
3. Admin visibility of household data: add a sign-up notice? (no action log by decision)
4. Which of S5 and S6 are wanted at all; they are "Could/Later".
5. How much manual entry per week is tolerable? Needs a measurement, e.g. count of entries per household per week from history events.

## NOT Building
Recipe sharing between households, Google sign-in, recipe import from a URL, week/day planner (all Won't or decided in the PRD).

## Order
S1 → S2 (finds real bugs, so before more features) → S3 → S4 → decisions S7 → S5/S6 as chosen.

## Validation Commands
```bash
KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh ./scripts/checks.sh
```
EXPECT: ruff, mypy, bandit, Django checks, tests ≥ 80% coverage pass per slice.

## Acceptance Criteria
- [ ] Every item above is built, answered or explicitly dropped
- [ ] Browser, phone and accessibility checks are reported as run or not run, never assumed
