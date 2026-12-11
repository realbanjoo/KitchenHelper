# tools/factory_cli: the Factory CLI

**Purpose**: deterministic Factory operations: validation, policy composition, capability
sync, verification with evidence, release authorization, ECC vendoring.
**Not responsible for**: running services, scheduling, calling LLMs, building products,
installing product dependencies.

Run via `bin/factory` (Factory checkout) or `.factory/runtime/bin/factory` (inside a
product). Needs Python ≥ 3.10 and `tools/requirements.txt`.

| Command | Inputs | Output | Exit |
|---|---|---|---|
| `validate FILE… [--requirements R]` | any Factory document (dispatch on `schema:`) | report | 0 valid / 1 invalid |
| `init DEST --name N [--factory-repo O/R]` | `templates/product` | new product + sync | 0 / 2 |
| `sync [--product P] [--check]` | product `factory.yaml`, catalog | vendored files + `.factory/lock.json`; `--check` reports drift | 0 / 1 |
| `verify [--product P] [--base REF] [--contract PATH\|auto] [--policy-from base\|worktree] [--out E] [--summary S]` | product checkout | `factory.evidence/v1` JSON + Markdown | 0 pass / 1 fail or incomplete |
| `release-check --evidence E --commit SHA [--product P] [--contract C] [--artifact F]… [--allow-no-contract]` | evidence, contract | `factory.release-decision/v1` JSON | 0 authorized / 1 refused |
| `ecc check` / `ecc vendor --from DIR` | `ecc.lock`, ECC checkout | integrity report / re-vendored subset | 0 / 1 |

Exit code 2 = usage or input error (message on stderr, no traceback).

## Modules
| File | Responsibility |
|---|---|
| `common.py` | root discovery, YAML/JSON I/O, sha256, glob semantics (`**` crosses `/`), git helpers |
| `schemas.py` | dispatch `schema:` id → `contracts/schemas/*.json`, Draft 2020-12 validation |
| `policy.py` | profile composition → `Policy` (+ digest) (ADR-0008) |
| `contract.py` | contract/requirements semantics: authorization, traceability, normative digest |
| `sync.py` | catalog, file plan per harness, sync, lock/source drift (ADR-0003) |
| `verify.py` | builtin governance checks, command checks, verdict, evidence, summary (ADR-0006) |
| `release.py` | release authorization rules |
| `ecc.py` | `ecc.lock` vendoring and integrity (ADR-0002) |
| `scaffold.py` | `init` from the template (`@@PLACEHOLDER@@` substitution) |
| `cli.py` | argument parsing only |

## Invariants
- Verdict: `pass` only if every blocking check is `pass`; any blocking `fail`/`error` →
  `fail`; otherwise any blocking `unavailable`/`skipped` → `incomplete`.
- A command check is `unavailable` if a `requires` tool is missing or exit code is 127.
- `verify` reads the policy from the base commit when `--base` is given (default).
- `sync` never overwrites a file it does not own (not in the previous lock).
- Contract digest excludes only `status`, `approvals`, `checkpoints`, `issue`.

## Testing
`python3 -m pytest` from the repo root (`tests/`): unit tests per module, an end-to-end
workflow on a generated product, and adversarial governance cases.

## Known limitations
- Command checks run with the job's environment (`shell=True`); isolation comes from the
  CI job (no secrets), not from the CLI.
- Glob semantics are a documented subset (no `[]` classes, no negation).
