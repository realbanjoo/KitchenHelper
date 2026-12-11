# Plan: Refactoring points from the size assessment

## Summary
Five refactoring points (the request counted six, five were listed; see Notes). Each is one PR, none changes behaviour. Numbers below were measured on `main` at 823b369.

## Baseline
- Tests: 19,217 lines, 1,245 test functions, 85 `parametrize` uses. Largest: `plans/test_cook_views.py` 613, `recipes/test_services.py` 586, `plans/test_cooking.py` 554, `curation/test_services.py` 475, `inventory/test_stock_views.py` 410, `inventory/test_services_add.py` 396, `households/test_views.py` 394. By folder: inventory 3,005, recipes 2,644, plans 2,280, e2e 1,910, core 1,446, previewctl 1,370.
- `previewctl/` (preview-server provisioning, ~2,300 lines with tests and `deploy/preview/`) lives in the product repo.
- `docs/prp/plans/completed/`: 4,995 lines.
- 72 silencing markers: 43 `type: ignore[attr-defined]`, 7 `[arg-type]`, 3 `[assignment]`, 2 `[misc]`, 1 each `[union-attr]`, `[operator]`, `[method-assign]`, one bare `type: ignore`; ruff `noqa`: S603 ×4, E402 ×3, S310 ×2, S404, S105, PT011, E731. Hot spots: `tests/catalog/test_github_source.py` 13, `tests/inventory/test_defaults.py` 11.
- `locale/fr/LC_MESSAGES/django.po`: 721 entries; 1 `fuzzy` (looks like the file header, to confirm); about 36 empty `msgstr` by a rough scan (some may be plural or multi-line forms, to confirm).

## Slices (do in this order; one PR each)

### R1. Archive completed plans (S, docs only; do first)
- Decide where: delete from `main` (history keeps them) or move to a `docs/archive/` zip/branch. Recommended: keep the 16 reports (they hold the evidence), delete the completed plans from the tree, tag the last commit containing them (`prp-plans-archive`), and add one line in the PRD "PRP Plan" column pointing to the tag.
- Fix every link to `plans/completed/` (PRD phase table, `CLAUDE.md` mention of `docs/prp/plans/`, reports). Check with `grep -rn "plans/completed"`.
- Also move the two merged open plans (structure hardening, UX improvements) into the same archive.
- VALIDATE: no dead links; checks unchanged.

### R2. Move `previewctl` out of the product repo (M) — DONE in this PR
Decision (Seb): move it and make it generic now. It now lives in `realbanjoo/preview-hetzner` (per-app `preview.toml`, hooks, reusable workflows). KitchenHelper keeps `preview.toml`, `deploy/preview/{prepare,summary,report}.sh`, `catalog_report.py` and two caller workflows. The notes below are the original plan.
- Scope to move: `previewctl/`, `tests/previewctl/`, `deploy/preview/`, `.github/workflows/preview.yml` and `preview-sweep.yml`, `docs/preview.md`, and the `pyproject.toml` entries (it references previewctl; also coverage/ruff/mypy paths).
- Target: a new repository (needs Seb's decision: new repo name, or fold into `factory-engineering` as a tool). Recommended: new small repo `kitchenhelper-previews`, since it is Hetzner-specific and not a Factory concern; it needs a CI of its own and the Hetzner token secret moved.
- Steps: (1) find couplings (`grep -rn previewctl`; does it import product code or only call its Docker image?); (2) create target repo with history via `git filter-repo --path` if wanted; (3) switch the workflows to check out the new repo or call it as a pinned package; (4) delete from the product repo, update `docs/development.md`, `docs/deployment.md`, `CLAUDE.md`; (5) re-run `./scripts/checks.sh` (coverage threshold may change).
- Risk: previews stop working mid-move. Mitigation: land the new repo and its workflow first, remove here second. Secrets are never copied into files.
- This slice needs a repository to be added to the project (`add_repo`) before work.

### R3. Review the 72 silenced warnings (M)
- Classify each marker: **fix** (remove the marker by typing it properly), **narrow** (keep, add reason comment and specific code), **keep** (justified, e.g. S603 for a fixed-argument subprocess).
- Likely fixes: the 43 `attr-defined` are mostly Django test-client/`response.context`/model-descriptor accesses; add typed helpers or `django-stubs` plugin settings instead of per-line ignores (start with `tests/catalog/test_github_source.py` and `tests/inventory/test_defaults.py`, which hold 24). Replace the bare `type: ignore`. Convert the 3 `E402` into proper import order or a per-file ignore with a reason.
- Enable `warn_unused_ignores` and ruff `PGH003`/`RUF100` so new unexplained markers fail CI. Output: a table in the PR of all 72 with the decision.
- Target: fewer than 20 markers left, each with a reason. Bandit/`S` ignores are kept only with a comment.

### R4. French translation check (S)
- Run `makemessages -l fr --no-obsolete --no-location`, `msgfmt --check -v`, list empty `msgstr`, `fuzzy` and `previous_msgid` entries; confirm whether the one `fuzzy` is only the header.
- Fill every genuine gap (French wording for foods "Aliment", level names, new strings from UX rounds 1–3), clear fuzzy flags, `compilemessages`.
- Add a test that fails when any non-header entry is empty or fuzzy (parse the `.po` with `polib` if already a dependency, otherwise a 15-line parser; no new dependency).
- Also check plural forms and that `.mo` is not committed if the repo ignores it.

### R5. Trim tests by 15–25% without losing coverage (L, last: R2 removes 1,370 lines by itself)
- Target: from 19,217 lines to about 14,500–16,300 lines (15–25%). Note R2 already removes ~1,370 (7%), so R5 itself must remove about 8–18% more; say in the PR which number counts.
- Method, per folder, biggest first (`plans/test_cook_views.py`, `recipes/test_services.py`, `plans/test_cooking.py`, the inventory tests, `core`, `households/test_views.py`, `curation/test_services.py`):
  1. Record baseline: coverage % and per-file coverage (`coverage json`) plus the count of tests.
  2. Collapse near-identical tests (same view, different input) into `pytest.mark.parametrize`; collapse repeated "GET returns 200 / forbidden for non-member / 404 for other household" blocks into one shared parametrized access test over all household URLs (`tests/factories.py` already exists from structure hardening Phase A).
  3. Move repeated setup into fixtures (`conftest.py` per app), not copy helpers.
  4. Never delete an assertion on behaviour; only merge. Do not touch e2e tests unless duplicated.
  5. After each folder: coverage must not drop (compare per-file, not only total) and the run is `./scripts/checks.sh`.
- Mutation spot check on 2–3 trimmed files (`mutmut` or manual) to prove merged tests still fail when behaviour changes. Report honestly if not run.
- Acceptance: line count reduced by the stated percentage, coverage ≥ baseline per file, test run time not higher.

## NOT Building
No behaviour or schema changes; no new dependencies; no weakening of mypy/ruff/bandit rules (R3 only tightens).

## Validation Commands
```bash
KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh ./scripts/checks.sh
```
EXPECT: ruff, mypy, bandit, Django checks and tests ≥ 80% coverage pass for every slice.

## Acceptance Criteria
- [ ] Completed plans archived, no dead links
- [ ] `previewctl` lives elsewhere and previews still deploy
- [ ] Every silenced warning is fixed, narrowed with a reason, or justified; new unexplained ones fail CI
- [ ] No empty or fuzzy French entries, guarded by a test
- [ ] Test lines down by the agreed percentage with per-file coverage not lower

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Merged tests hide a lost case | M | H | Per-file coverage compare, mutation spot check, merge only |
| Preview workflow breaks during move | M | M | New repo first, delete second |
| Typing fixes cascade | M | M | Small commits, one marker family at a time |

## Notes
- The request said six points and listed five; if a sixth exists (e.g. splitting the large files from the structure plan, or the "Plan the week" title), tell me and it becomes R6.
- Order rationale: R1 and R4 are cheap and independent; R2 before R5 so the test baseline is final; R3 can run in parallel with R2.
