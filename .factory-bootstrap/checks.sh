#!/usr/bin/env bash
# The project's checks: exit 0 only when a branch is fit to review. The factory's gate runs them in its sandbox, in the
# job's checkout, after .factory-bootstrap/hooks/setup-worktree (pnpm install); the `checks` workflow runs the same on
# every pull request.
# fb: require-new-tests
set -euo pipefail
export CI=true TURBO_TELEMETRY_DISABLED=1
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
