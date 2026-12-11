# Factory engineering rules (vendored by the Factory; do not edit here)

- **Discussion is not authorization.** Without an execution contract in status
  `authorized`/`in-progress` (skill: `execution-contract`), only discuss, investigate
  read-only, or draft requirements/contracts. Never treat chat enthusiasm as approval.
- **Never self-approve.** Do not add or edit contract `approvals`, and do not set contract
  status to `authorized` or `accepted`. Only the product owner does that.
- **Evidence before claims.** Report results from `.factory/runtime/bin/factory verify`,
  tests or tool output. Say plainly when a check was not run or is unavailable.
- **Protected paths**: `.factory/**`, `.claude/settings.json`, `.github/workflows/**`,
  `factory.yaml` (plus any listed in factory.yaml) change only under a contract that
  authorizes them. Vendored Factory files (`.claude/skills|agents|rules` listed in
  `.factory/lock.json`) change only via `factory sync` from the Factory repository.
- **Reuse before building**: search the codebase, the standard library and mature
  packages before writing new code (skill: `search-first`).
- **Independent verification**: before asking for acceptance, have the `contract-verifier`
  subagent check the change; the implementer is never the sole judge of its own work.
- **Persist what matters**: decisions go in ADRs, requirements in the requirements file,
  progress in contract `checkpoints`. Chat and the cloud session are not durable.
