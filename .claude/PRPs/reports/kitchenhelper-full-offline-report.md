# Implementation Report: Fully offline mode

## Summary
**Part A**: every household page (stock, recipes, plan, groceries, tools, more, the action pages,
the household list and the sync page) is saved by the service worker (network first, copy refreshed
on each visit, newest 300 kept) and pre-fetched in the background two taps deep. The saved copy has
no flash messages and carries its save time (shown in the offline banner). The installed app opens
on the saved household list. Background fetching can be turned off with `KH_OFFLINE_PREFETCH`.

**Part B**: use/move/discard stock, plan done/eaten/cooked/remove, tool owned/missing/remove and
saving shopping are kept on the phone when sent without signal, marked "Waiting to be sent", counted
in a link on every page, listed on `/sync/`, and sent one at a time in order when back online. Each
form carries a request id; `ProcessedRequestMiddleware` applies an id once (kept only when the
request redirected). Changes that cannot be applied stay on the sync page with the reason.

## Validation
`./scripts/checks.sh` green (ruff, mypy, bandit, Django checks, migrations, translations, tests,
coverage above 96%). E2E: 14 passed, including navigation offline, queue then send once, a
change that no longer applies, and offline sign-out refused.

## Review fixes (reviewer agent)
Middleware moved after the forced-password-change check (a held-back change is no longer recorded
as applied); the worker stores the id it makes up; 5xx/408/429 keep the change pending; navigation
tabs are never marked "waiting"; other accounts' entries show no label; offline sign-out is refused
instead of wiping the phone; a missing helper script cannot freeze sending; backslash refused in the
return address.

## Not verified
Real phone and flaky connections; two phones changing the same item; PostgreSQL for the new
`core` migration (new table only); browser checks at 320/390/768/1280 px in light and dark and the
accessibility and click-path audits (banner, pending link, sync page, toast); iOS cache eviction.

## Known limits
Changes are dated when sent. Creating or editing things offline is not supported. The saved page
is not patched locally beyond the "Waiting" mark. A permanent 403 would be retried on each load.
