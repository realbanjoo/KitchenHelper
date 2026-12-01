# KitchenHelper

A kitchen helper for friends who each run a household: keep an inventory with expiry dates, manage
recipes and meal plans, and build grocery lists that stay linked to what you have and what you plan
to cook. The interface is available in French and English.

**Status:** Phase 1 (foundation and deployment), Phase 2 (inventory), Phase 3 (recipes), Phase 4 (meal plan) and Phase 5 (grocery list) are built. Households keep
their stock with expiry dates (weight, volume, whole items or "a bit left"), add things in a tap
from catalog defaults, record what was used, moved or thrown away, track bought and cooked dishes,
and keep a tool list. They browse the catalog recipes, scale them to the number of servings, see
which required tools they lack, copy a recipe to make it their own, and write their own recipes.
They keep one running plan of what they intend to cook and for how many portions, see what
their stock does not cover, and confirm a cooked meal with the amounts already filled in; prepared
portions go to the fridge. The grocery list is worked out from the plan and the stock; after shopping, one review page adds everything bought to the stock.

## Preview on demand

See [docs/preview.md](docs/preview.md): one button on GitHub starts a temporary server.

## Run it

You need a machine with Docker and Docker Compose (a private VM, a friend's VM or a cloud host).

```bash
cp .env.example .env          # then edit it: secret key, hosts, first admin
docker compose up -d
```

Open `http://localhost:8000`, sign in as the first admin, and choose a new password when asked.
Step-by-step instructions, HTTPS, email and updates are in [docs/deployment.md](docs/deployment.md).

## Documentation

| Document | For |
|----------|-----|
| [docs/deployment.md](docs/deployment.md) | Installing and updating the server |
| [docs/operations.md](docs/operations.md) | The catalog repository, backups and restore, running the instance |
| [docs/development.md](docs/development.md) | Working on the code (conventions, commands) |
| `.claude/PRPs/prds/kitchenhelper.prd.md` | What is being built and why |
| `starter-catalog/` | The starter ingredient, tool and recipe files |

## Privacy

Households are private from each other, but **admins can see and do everything**, including inside
every household. Tell the people who use your instance.

## Development

```bash
uv sync
./scripts/checks.sh           # lint, types, security scan, tests (80% coverage required)
```

## About the `.claude/` folder

The repository also holds [ECC](https://github.com/affaan-m/ECC) (Everything Claude Code, v2.2.3, MIT,
full profile) installed for this project under `.claude/`: agents, skills, commands, rules and hooks. They
load in Claude Code sessions on this repository, including cloud sessions started from the Claude app.
