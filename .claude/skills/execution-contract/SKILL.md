---
name: execution-contract
description: Draft, validate and maintain Factory execution contracts (contracts/EC-*.yaml) that authorize and bound AI implementation work. Use when turning an agreed requirement into authorized work, when starting or resuming implementation, when recording a checkpoint/handover, or when the user asks whether work is authorized. Do not use for open-ended discussion; discussion never authorizes implementation.
---

# Execution contracts

An execution contract turns an agreed need into a bounded, verifiable unit of work. It is
the hand-off between **discussion** (anything goes, nothing changes) and **authorized
implementation** (code changes, within scope, against criteria).

Schema: `.factory/runtime/contracts/schemas/execution-contract.v1.schema.json`.
Validate with `.factory/runtime/bin/factory validate contracts/EC-XXXX.yaml --requirements docs/requirements/requirements.yaml`
(needs `pip install -r .factory/runtime/tools/requirements.txt` once per session).

## Rules

1. **No contract, no implementation.** Only change product code when a contract with
   status `authorized` or `in-progress` covers it. Otherwise: discuss, investigate
   read-only, or draft a contract with status `proposed`.
2. **Never self-approve.** Only the product owner adds `approvals` entries. Do not write,
   edit or remove approvals, and never move status to `authorized` or `accepted` yourself.
   If the product owner approves in chat, ask them to record it (issue/PR comment) and put
   that link in `ref`, or record exactly what they said and when, quoting it in `note`.
3. **Stay in scope.** `scope.paths` is checked by `contract-scope`; protected paths
   (`.factory/**`, `.github/workflows/**`, `factory.yaml`, ...) fail `protected-paths`
   unless listed in `scope.authorized_protected_paths` with an authorization approval.
   If scope must grow, stop and propose a contract change; do not widen it silently.
4. **Terms are frozen once verified.** Changing objective, scope, criteria or risk after
   verification invalidates the evidence (`release-check` compares a digest). Only
   `status`, `approvals`, `checkpoints` and `issue` may change afterwards.
5. **Evidence over claims.** "Done" means `factory verify` evidence with verdict `pass`
   for the exact commit. Report unavailable checks as unavailable, never as passed.

## Drafting a contract

1. Read `docs/requirements/requirements.yaml`; reference existing `REQ-NNN` IDs and their
   criteria (`REQ-001.AC1`). If the need is not captured yet, propose a requirement first
   (EARS style: "When <trigger>, the <system> shall <response>").
2. Pick the `workflow` (feature, bugfix, refactor, architecture, security, documentation,
   maintenance, release) and a `risk.level`: high/critical for auth, payments, personal
   data, data migrations, irreversible operations or production infrastructure.
3. Keep `scope.paths` tight; list explicit `out_of_scope` items to prevent drift.
4. Add contract-local criteria (`AC1`...) only for things not in the requirements file.
5. `verification.required_checks` may only *add* blocking checks (e.g. `python.tests`).
6. Next free ID: highest `EC-NNNN` in `contracts/` plus one. Status starts at `proposed`.
7. Validate, commit, and ask the product owner to authorize it (issue comment or PR review).

## During and after implementation

- Set status `in-progress` when you start (only if already authorized).
- Append a `checkpoints` entry at each meaningful stop: what was done, commit, next steps,
  open questions. This is what lets another session or agent resume.
- When done, run `factory verify --base <merge-base>` locally, then set status
  `delivered` and open the PR. The product owner moves it to `accepted`.

Minimal example:

```yaml
schema: factory.execution-contract/v1
id: EC-0002
title: Add CSV export
workflow: feature
objective: Let users download the filtered table as CSV.
status: proposed
requirements: [REQ-004]
acceptance_criteria: [REQ-004.AC1, {id: AC1, criterion: "Filename contains the export date"}]
scope: {paths: ["src/app/export/**", "tests/**"], out_of_scope: ["Excel format"]}
verification: {required_checks: [python.tests]}
risk: {level: low}
```
