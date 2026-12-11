# profiles: composable engineering standards

**Purpose**: declare, per concern (baseline, language, risk...), which capabilities a
product receives, which checks verify it and which paths are protected.
**Not responsible for**: installing tools (products declare their dev dependencies;
the verify action installs only Factory tools such as gitleaks) or running checks.

Schema: `factory.profile/v1`. Composition rules: [ADR-0008](../docs/adr/0008-explicit-profile-composition.md).

| Profile | Requires | Adds |
|---|---|---|
| `common` | – | governance builtins, gitleaks secret scan, core skills/agents/rule (incl. caveman) and the PRP + planning/review slash commands, protected paths |
| `python` | common | ruff format, ruff lint, pytest; python-testing, python-reviewer, tdd-guide |
| `django` | common, python | Django skills (patterns, security, TDD, verification, migrations, i18n, e2e), django-reviewer, e2e-runner; `manage.py check` and migration check as non-blocking signals |
| `ui` | common | frontend design direction, design system, interface polish, WCAG accessibility, click-path audit, a11y-architect |
| `container` | common | docker-patterns, deployment-patterns |
| `high-risk` | common | contract validity and scope become **blocking**; security-review, security-reviewer, architect |

## Several profiles at once
A product lists **any number** of profiles in order in `factory.yaml` (`profiles: [common, python, django, ui, container, high-risk]`).
Each `requires` must appear earlier in the list. Capabilities and protected paths are unioned;
a later profile replaces an earlier check with the same ID. Overlay profiles (`ui`, `container`,
`django`, `high-risk`) are meant to be combined with a technology profile, not to replace it.

## Checks
- `run`: shell command at the product root; `requires` lists executables (missing →
  `unavailable`, which never counts as pass).
- `builtin`: `sync-integrity`, `protected-paths`, `contract-valid`, `contract-scope`
  (implemented in `tools/factory_cli/verify.py`).
- `blocking: false` makes a check a *signal*: reported, but it does not affect the verdict.
- IDs are `<area>.<name>`; a contract can make any check blocking via `required_checks`.

## Adding a technology profile (example: TypeScript)
Create `profiles/typescript.yaml` with `requires: [common]`, checks such as
`npx --no-install eslint .` / `npx --no-install tsc --noEmit` / `npm test`, and catalog
capabilities (e.g. ECC `typescript-reviewer`). Bump `version` when its meaning changes.
No CLI change is needed (REP-12, ARCH-AT-07).
