# KitchenHelper

Manage pantry inventory, expiry dates, recipes, meals and shopping lists in one system.

## Prerequisites

- Node 26 (the version in `.nvmrc`; run `nvm use` to pick it up)
- pnpm, at the version pinned in the `packageManager` field of `package.json` (for example via `corepack enable`)

## Setup

```sh
pnpm install
```

## Scripts

Run these from the repository root:

| Command             | What it does                                           |
| ------------------- | ------------------------------------------------------ |
| `pnpm build`        | Builds every package through Turborepo                 |
| `pnpm lint`         | Lints every package with ESLint through Turborepo      |
| `pnpm typecheck`    | Type-checks every package with `tsc` through Turborepo |
| `pnpm test`         | Runs every package's Vitest suite with coverage        |
| `pnpm format`       | Formats the repository with Prettier                   |
| `pnpm format:check` | Checks formatting with Prettier without writing        |

## Layout

- `packages/config`: shared TypeScript base config, ESLint flat config and Prettier config (`@kitchen/config`).
- `packages/domain`: pure domain logic (`@kitchen/domain`), tested with Vitest at 90 % line coverage or more.
- `.github/`: GitHub Actions workflows used by the factory automation.
- `.factory-bootstrap/`: files installed by the factory bootstrap; not edited by hand.

`packages/domain` must stay free of I/O and of imports from other `@kitchen/*` packages. Its ESLint config rejects Node built-in modules, database clients (`pg`, `postgres`, `drizzle-orm`) and `@kitchen/*` imports.
