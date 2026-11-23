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
| `pnpm dev`          | Starts the web app on http://localhost:3000            |
| `pnpm build`        | Builds every package through Turborepo                 |
| `pnpm lint`         | Lints every package with ESLint through Turborepo      |
| `pnpm typecheck`    | Type-checks every package with `tsc` through Turborepo |
| `pnpm test`         | Runs every package's Vitest suite with coverage        |
| `pnpm format`       | Formats the repository with Prettier                   |
| `pnpm format:check` | Checks formatting with Prettier without writing        |

## Layout

- `apps/web`: the Next.js App Router web app (`@kitchen/web`). It serves French and English pages under `/fr` and `/en` through next-intl, redirects `/` by the `NEXT_LOCALE` cookie, then `Accept-Language`, then `fr`, and exposes `GET /api/health`.
- `packages/config`: shared TypeScript base config, ESLint flat config and Prettier config (`@kitchen/config`).
- `packages/domain`: pure domain logic (`@kitchen/domain`), tested with Vitest at 90 % line coverage or more.
- `packages/i18n`: the French and English message catalogs and the locale config (`@kitchen/i18n`; locales `fr` and `en`, default `fr`).
- `.github/`: GitHub Actions workflows used by the factory automation.
- `.factory-bootstrap/`: files installed by the factory bootstrap; not edited by hand.

`packages/domain` must stay free of I/O and of imports from other `@kitchen/*` packages. Its ESLint config rejects Node built-in modules, database clients (`pg`, `postgres`, `drizzle-orm`) and `@kitchen/*` imports.

`packages/i18n` imports no other `@kitchen/*` package. `apps/web` may import only `@kitchen/i18n` and `@kitchen/domain`. ESLint enforces both rules.

`pnpm lint` also runs two checks for the web app's text:

- catalog parity: `packages/i18n` fails when a key is in `fr.json` but not in `en.json`, or the other way round, and prints each missing key as a dotted path;
- no literal JSX text: `apps/web` fails on text written directly in JSX. Put user-visible text in the catalogs instead.
