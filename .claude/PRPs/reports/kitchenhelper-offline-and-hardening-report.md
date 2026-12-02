# Implementation Report: Offline lists and hardening (Phase 7)

## Summary
The grocery list and plan open without signal after one online visit; ticks on the list are kept
on the phone and saving waits for a connection. Signing out clears saved pages and ticks. Added a
standalone translated 500 page, a stale-backup healthcheck (`check_backup`), Docker log rotation,
a CI dependency audit and Dependabot. Barcode scanning and the Git push of the catalog export are
deferred (user scope choice).

## Tasks Completed
| # | Task | Status |
|---|---|---|
| 1 | Service worker (`core/static/core/sw.js`) | Complete |
| 2 | Offline page and banner | Complete |
| 3 | Ticks kept in `localStorage`, save disabled offline | Complete |
| 4 | Clear caches and ticks on sign out | Complete |
| 5 | Custom 500 page (`handler500`) | Complete |
| 6 | `check_backup` + compose healthcheck | Complete |
| 7 | Log rotation, `pip-audit` job, Dependabot | Complete |
| 8 | French strings, docs, PRD | Complete |

## Validation
`./scripts/checks.sh`: ruff, mypy, bandit, Django checks, migrations check, 1386 tests, coverage 96.9%.
E2E: 10 passed, including the new `tests/e2e/test_offline.py` (offline reload, kept ticks, save
after reconnect, caches emptied on sign out).

## Not verified
- Real phone in a shop; browser checks at 320/390/768/1280 px in light and dark for the banner and offline page; accessibility and click-path audits.
- The compose healthcheck and `pip-audit` job were not run (no Docker here, CI-only).
- The `pip-audit` command syntax runs first in CI.

## Review fixes (reviewer agent)
Offline page made standalone (no user name or CSRF in the saved copy); ticks no longer removed on
submit (a successful save changes the list signature, so old ticks drop on the next load); "Tick all"
is kept; saved pages and ticks are cleared on sign out and on any signed-out page, with or without
a service worker; cache write failures no longer look like being offline.
Known limits: the installed app's start address `/` shows the offline page without signal (the saved
list opens from its own address); static files may be one load stale after a deploy.

## Deviations
- 500 view is a small `server_error` function (renders `500.html` with no context) rather than Django's default, so it is tested directly.
- Cache clearing keeps `/offline/` so the fallback still works after sign out.

## Tests Written
`tests/backups/test_check.py` (7), `tests/ops/test_compose.py` (2), additions to `tests/core/test_views.py` (5), `tests/e2e/test_offline.py` (1).
