# Implementation Report: KitchenHelper Foundation and Deployment (Phase 1)

## Summary
Django 5.2 / Python 3.13 / SQLite (WAL) app with: email sign-in, forced first-login password change, password reset by email and admin link, seeded admin, several admins, blocking; households with moderators, 24h single-use invitation links, strict isolation; bilingual (EN/FR) ingredient and tool catalog with measures, CSV import/export, GitHub/local seeding of a private starter catalog; nightly SQLite backups with restore; Docker Compose deployment (optional Caddy HTTPS); CI and a single `./scripts/checks.sh`.

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static analysis | Pass | ruff, ruff format, mypy (django-stubs), bandit |
| Unit and integration tests | Pass | 313 tests, 96% coverage (gate 80%) |
| Browser test | Pass | 1 Playwright first-run journey |
| Fresh clone | Pass | `./scripts/checks.sh` passes on a clean clone of the pushed branch |
| Docker build, `smoke_test.sh`, `restore_rehearsal.sh` | **Not run** | No Docker daemon in this sandbox. `docker compose config` validated only |
| Private GitHub fetch | **Mocked only** | Needs a real token to confirm |
| CI workflow | **Not run** | First run happens on push to GitHub |

Real flows were checked with throwaway gunicorn/SQLite: forced password change, household creation, invite sign-up, French switch, double catalog seeding (116 ingredients, 23 tools, idempotent), backup, damage, restore, and restore onto an empty second machine.

## Deviations
- CI actions pinned by major tag, not commit SHA (lookup not possible in the session).
- Added `scripts/checks.sh` as the single check entry point.
- Tests-first was followed, but a failing (RED) run was not recorded for every task.
- Secret key minimum raised to 50 characters after review.

## Review findings fixed
Code and security reviews led to: `backups` app hidden by ignore rules (now tracked); admin sign-in page redirected to the rate-limited login; 5 MB request limit; invitation/reset tokens redacted from gunicorn logs; invite page never cached; last active admin cannot be blocked or demoted; accounts not deletable in admin; backup files 0600 with retry on failure; CSV parser and repo-name hardening; translated seeding messages.

## Deferred
Content Security Policy; shared (cross-worker) rate-limit cache; confirming CI, Docker image and private-repo fetch on a real machine.

## Next Steps
- [ ] Run `scripts/smoke_test.sh` and `scripts/restore_rehearsal.sh` on a machine with Docker
- [ ] Review the branch and open a PR when ready
- [ ] Plan Phase 2 (inventory)
