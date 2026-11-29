# KitchenHelper

## Problem Statement

Friends who each run their own household waste food, struggle to find recipe ideas, and spend too much effort on grocery shopping. Free tools handle recipes, meal plans and shopping lists, but they don't keep inventory in sync with meals and groceries, and the apps that do charge for sharing or planning. Not solving it means continued food waste and an inventory that drifts from reality, which is why tracking apps get abandoned.

## Evidence

- Stated by the requester (the primary user): food is wasted, recipe inspiration is lacking, grocery effort is high, and they work manually today because they can't pay for existing solutions. Source: requester interview. Sample size is one; needs validation with the friends.
- Self-hosted free tools (Mealie, Tandoor, KitchenOwl) cover recipes, meal plans and shopping lists but are not described as having real inventory tracking. Source: web research, vendor and blog descriptions.
- Paid apps with pantry plus plan plus list (Cooklist, PantrySmart, Cartplate) gate household sharing or meal planning behind subscriptions. Source: App Store listings.
- Anecdotal only: inventory apps are abandoned when upkeep outweighs benefit or expiry data is wrong. Source: one developer thread and app-store reviews, no retention data. Needs validation.
- Assumption - needs validation through: a two-week baseline where each household logs food they throw away.

## Proposed Solution

A phone-friendly web app for a small group of friends where each household has one shared kitchen. Ingredients, recipes, the meal plan and the grocery list are all linked. Stock changes are entered by hand, but every entry is pre-filled with a sensible default: what you bought adds to inventory, what you used subtracts from it, the meal plan generates the grocery list from what is missing, and inventory with expiry dates drives what to cook. We build rather than adopt because no free tool links all of these. The server is packaged to deploy in one step on a private VM, a friend's VM or a cloud host, so nobody depends on a particular provider.

## Key Hypothesis (proposed, needs confirmation)

We believe an integrated inventory, recipe, meal-plan and grocery list whose entries are pre-filled with sensible defaults will reduce food waste and keep inventory matching reality for a small group of friends' households.
We'll know we're right when, after 8 weeks of use, households report TBD% fewer thrown-away items than their baseline and a spot check of stock against the real fridge and pantry matches TBD% of items. Targets TBD - need a baseline first.

## What We're NOT Building

- Nutrition tracking - explicitly out of scope by the requester.
- Store price comparison - explicitly out of scope by the requester.
- Public launch, billing, ads or growth features - the audience is the requester's friends.
- Native app-store apps - a phone-friendly web app is enough (assumption).
- Recipe sharing between households - households are private in v1 (assumption).
- Barcode scanning in v1 - possible later; manual entry with defaults first (assumption).
- A hosted service run by us - friends deploy their own instance or share one (see decisions).

## Success Metrics

| Metric | Target | How Measured |
|--------|--------|--------------|
| Food thrown away per household | TBD - baseline needed | Self-logged discard events versus a two-week baseline |
| Inventory accuracy | TBD - baseline needed | Periodic spot check of app stock against the real kitchen |
| Weekly active households | TBD, proposed: all friend households active weekly after 8 weeks | Usage events |
| Entries accepted from the suggested default without editing | TBD | Share of shopped, consumed and expiry entries saved unchanged |
| Time to deploy on a clean VM | TBD, proposed: under 30 minutes following the docs | Timed trial by someone other than the author |

## Open Questions

- [ ] MVP scope, must-haves and hypothesis targets are proposals, not confirmed by the requester.
- [ ] How is a recipe written in other units (cups, tablespoons, "2 onions" when the catalog unit is grams) mapped to the ingredient's single unit, especially when imported from a URL? Needs a design spike; a review step before saving is the fallback.
- [ ] What are the level steps for items measured by feel (salt, spices, oil)? Proposal: full, a lot left, a bit left, almost empty, out. Does a recipe's "a pinch" lower the level, or only the user's manual choice?
- [ ] Does the default shelf life depend on where the item is stored (fridge, freezer, pantry)? Does the admin fill shelf lives by hand, or start from a public dataset (licence to check)?
- [ ] Who can add or edit catalog ingredients: only the admin, or any household (with both names) subject to admin review?
- [ ] Where does the starter catalog of ingredients with French and English names come from (hand-curated, or an open multilingual food dataset)? Licence and coverage need checking.
- [ ] Who is the instance admin, can a person belong to more than one household, and how does a household invite its members?
- [ ] Google sign-in needs a stable HTTPS address and a Google developer app registered by whoever hosts the instance. How is a lost password handled for login/password accounts (email sending, or admin reset)?
- [ ] Backups: a built-in nightly backup with an off-VM copy is proposed; requester to confirm. How are updates applied?
- [ ] Which technology stack? To decide at planning; it must satisfy the one-step deployment requirement.
- [ ] How much manual entry per week will users tolerate, even with defaults? Not measured.

---

## Users & Context

**Primary User**
- **Who**: The requester and their friends, each with a household of one or more people.
- **Current behavior**: Manage inventory, recipes, plans and lists manually, since paid tools aren't an option.
- **Trigger**: Planning the week's meals or shopping, and discovering food that has gone off.
- **Success state**: The app already knows what's in the kitchen and what is planned, and each entry takes a few taps because the defaults are usually right.

**Job to Be Done**
When I'm planning meals or shopping, I want the app to already know what's in my kitchen and what I plan to cook, so I can waste less food and spend less effort on groceries.

**Non-Users**
The general public and commercial users. No support, billing or growth work is planned for them.

---

## Solution Detail

### Quantities (decided by the requester)

Quantities use measures that match how people think about each ingredient. Each catalog ingredient has exactly one measure type and one unit. Stock, recipes, plans and grocery lists all use that same unit for that ingredient, so amounts compare directly with no conversion:

| Measure type | Examples | Notes |
|--------------|----------|-------|
| Weight or volume | 300 g flour, 1 l milk | Metric units |
| Whole items | 2 onions, 1 cauliflower | Counted, not weighed |
| Level | salt, spices, oil: full, a lot left, a bit left, almost empty, out | For things not measured; level names are a proposal |

### Languages (decided by the requester)

Every ingredient must have both a French and an English name, including ingredients users add themselves: the app requires both before saving. The interface is available in both languages.

### Manual entry with defaults (decided by the requester)

Nothing updates inventory silently. Three kinds of entry are made by hand, and each is pre-filled with a suggestion for every ingredient:

- **Shopped**: quantity (a typical pack size) and expiry date (typical shelf life for that ingredient).
- **Consumed**: when a meal is cooked, the app suggests the subtraction (the recipe's amount for the portions cooked, or one level step down for level items); the user validates or edits it before it is applied.
- **Expiry dates**: suggested from the default shelf life the admin configured for that ingredient in the catalog, editable at any time.

A user can accept a default in one tap or change it. Defaults are the main answer to the research finding that apps get abandoned when entry is too much work.

### Core Capabilities (MoSCoW)

Priorities below are proposals except where marked as stated by the requester.

| Priority | Capability | Rationale |
|----------|------------|-----------|
| Must | One instance serving several households, each private, with sign-in by login/password or Google | Stated |
| Must | Instance admin who configures the catalog, including default shelf lives | Stated |
| Must | Built-in nightly backup with a documented off-VM copy and restore | Proposed after the requester asked for advice |
| Must | Ingredient and recipe catalog with French and English names on every ingredient | Stated; the base for matching everything else |
| Must | French and English interface | Stated |
| Must | Quantities as weight or volume, whole items or levels | Stated |
| Must | Inventory with manual quantity and expiry entry, with default suggestions | Stated |
| Must | Manual entry of shopped and consumed ingredients, pre-filled | Stated |
| Must | Recipes and a weekly meal plan, including meal prep sessions | Stated |
| Must | Grocery list generated from the plan minus inventory | Stated: groceries consider planned meals and inventory |
| Must | Server that deploys in one step on a private VM, a friend's VM or a cloud host | Stated |
| Should | Recipe import from a URL | Reduces data entry |
| Should | "Use what expires soon" recipe and plan suggestions | Stated: inventory is used to optimise meal prep |
| Should | Discard logging | Needed to measure food waste |
| Could | Barcode scanning for adding items | Reduces entry effort; free lookup exists |
| Could | Offline use of lists | Useful in stores |
| Won't | Nutrition tracking | Out of scope (stated) |
| Won't | Store price comparison | Out of scope (stated) |
| Won't | Recipe sharing between households | Deferred; privacy first |

### MVP Scope

Proposed: one household can sign in on a server deployed from the packaged setup, keep a catalog of ingredients (with both names) and recipes, record inventory with default-assisted shopped, consumed and expiry entries, plan a week of meals, get a grocery list of what is missing, and see items nearing expiry. That is the smallest loop that tests the hypothesis. Several households and the suggestion features follow once the loop works for one.

### User Flow

1. Add ingredients (both names) and recipes.
2. Add what's in the kitchen: quantity and expiry arrive pre-filled.
3. Plan the week, including a meal prep session.
4. Open the grocery list: everything the plan needs that inventory doesn't cover.
5. Shop, confirm what you bought (defaults pre-filled); it joins inventory.
6. Cook, confirm what you used (defaults pre-filled); it leaves inventory.
7. Items near expiry are surfaced when planning the next week.

---

## Technical Approach

**Feasibility**: HIGH

**Architecture Notes**
- Server packaged as containers with one command to start, configured through environment variables, so it runs the same on a private VM, a friend's VM or a cloud host.
- No dependency on a specific cloud provider or managed service. Sign-in, database and file storage run inside the deployment.
- Login/password sign-in works anywhere. Google sign-in is optional and switched on by configuration, because it needs a stable HTTPS address and a Google developer app registered by the host.
- All persistent data in one place (a database volume), so backups and moves between hosts are simple. A built-in scheduled job writes dated backup files there for copying off the VM (proposed).
- One instance serves several households; each household is a separate data space, and an instance admin role manages the shared catalog.
- Phone-friendly web app (installable), served by the same deployment.
- Quantity model with three measure types (weight or volume, whole items, level). Each ingredient has exactly one unit used everywhere, so there is no conversion logic.
- Every ingredient stores a French and an English name; required on create.
- Default suggestions (pack size, shelf life) are data attached to catalog ingredients, set by the admin. The consumption suggestion comes from the recipe and the portions cooked.
- Optional later: recipe import from a URL with an open-source parser, and free barcode lookup (Open Food Facts, which needs attribution and a custom User-Agent).
- HTTPS and a domain name are left to the host (a reverse proxy in front); the docs should show a worked example.

**Technical Risks**

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Recipes written in other units (cups, tablespoons) don't fit the ingredient's single unit | H | Design spike on mapping; review step when typing or importing a recipe; admin chooses the unit per ingredient |
| Defaults are wrong (bad shelf life) and users stop trusting dates | H | Admin owns shelf lives; defaults are only suggestions users can edit; admin adjusts the catalog when corrections pile up |
| Inventory drifts because manual entry is too much work | H | Pre-filled defaults, one-tap confirm, measure how often defaults are accepted |
| Deployment is harder than expected for friends | M | One-command start, a documented clean-VM test, same setup for local, VM and cloud |
| Data loss on a lightly administered VM | M | Built-in nightly backup, copy kept off the VM, restore tested in phase 1 |
| No managed provider means the app owns sign-in and security, and one instance now serves several households | M | Use a proven library; Google sign-in optional; review sign-in and household isolation before sharing the instance |
| Catalog completeness: both names required slows users down | M | Large starter catalog with both names; app suggests but never fills a name silently |
| Recipe import is incomplete or inaccurate | M | Always let the user review and edit an imported recipe |

---

## Implementation Phases

<!--
  STATUS: pending | in-progress | complete
  PARALLEL: phases that can run concurrently (e.g., "with 3" or "-")
  DEPENDS: phases that must complete first (e.g., "1, 2" or "-")
  PRP: link to generated plan file once created
-->

| # | Phase | Description | Status | Parallel | Depends | PRP Plan |
|---|-------|-------------|--------|----------|---------|----------|
| 1 | Foundation and deployment | Packaged server, login/password and Google sign-in, admin role, households, French/English, bilingual catalog, quantity model, nightly backup | pending | - | - | - |
| 2 | Inventory | Stock with measures, expiry dates, manual shopped/consumed entry with defaults, discard logging | pending | with 3 | 1 | - |
| 3 | Recipes | Recipe catalog, manual entry, ingredients linked to the catalog | pending | with 2 | 1 | - |
| 4 | Meal plan | Weekly plan including meal prep sessions, cooked entry pre-filled from the recipe | pending | - | 2, 3 | - |
| 5 | Grocery list | List generated from plan minus inventory, shopped entry pre-filled | pending | - | 4 | - |
| 6 | Smart suggestions | Use-what-expires-soon suggestions for recipes and planning | pending | with 7 | 5 | - |
| 7 | Import and polish | Recipe import from a URL, offline lists, backups guide, optional barcode scanning | pending | with 6 | 5 | - |

### Phase Details

**Phase 1: Foundation and deployment**
- **Goal**: A server anyone can start on their own machine, with sign-in, private households and both languages.
- **Scope**: Containerized setup with one start command, login/password and optional Google sign-in, instance admin role with catalog and shelf-life configuration, household creation and joining, nightly backup with a tested restore, French and English interface, ingredient catalog requiring both names with a starter set, the quantity model with its three measure types, default-suggestion data design.
- **Success signal**: Someone other than the author follows the docs on a clean VM and has a running instance and can restore a backup onto a second VM; two test households cannot see each other's data; the interface switches between French and English.

**Phase 2: Inventory**
- **Goal**: A household can record what it has and when it expires, quickly.
- **Scope**: Add, edit and remove stock in any of the three measure types; shopped and consumed entries pre-filled with defaults; expiry suggestions; a view sorted by expiry; discard logging.
- **Success signal**: Entries can be confirmed in one tap, and expiring items stand out.

**Phase 3: Recipes**
- **Goal**: A household can keep a recipe catalog tied to the ingredient catalog.
- **Scope**: Create and edit recipes with ingredients (amounts in the ingredient's measure type), steps and servings.
- **Success signal**: A recipe's ingredients match catalog entries, in either language.

**Phase 4: Meal plan**
- **Goal**: A household can plan a week and see whether inventory covers it.
- **Scope**: Weekly calendar, meal prep sessions, a cooked entry pre-filled with the recipe's amounts, shortfall shown per meal.
- **Success signal**: Confirming a cooked meal updates inventory with the amounts the cook agreed to.

**Phase 5: Grocery list**
- **Goal**: The grocery list reflects the plan and the inventory.
- **Scope**: Generate the list from planned meals minus stock, merge duplicates, confirm what was bought with default quantity and expiry.
- **Success signal**: A full loop of plan, shop and cook leaves inventory matching what really happened.

**Phase 6: Smart suggestions**
- **Goal**: Inventory drives what to cook.
- **Scope**: Suggest recipes that use items near expiry; flag plan changes that would avoid waste.
- **Success signal**: Suggestions appear for items expiring soon and are judged useful by the friends.

**Phase 7: Import and polish**
- **Goal**: Cut data entry effort and make the server easy to keep running.
- **Scope**: Import a recipe from a URL, offline lists, update guide and off-site backup guide, optional barcode scanning.
- **Success signal**: A typical recipe imports with few manual edits.

### Parallelism Notes

Phases 2 and 3 can run together once the foundation exists: inventory and recipes share only the catalog. Phases 6 and 7 can run together after the grocery list, since suggestions and import don't depend on each other.

---

## Decisions Log

| Decision | Choice | Alternatives | Rationale |
|----------|--------|--------------|-----------|
| Build or adopt | Build | Self-host Mealie, Tandoor or KitchenOwl | Requester wants one integrated app; none of those track inventory in depth |
| Audience | Requester and friends | Public product | Small trusted group; no billing or growth work |
| Quantities | Weight or volume, whole items, and levels for feel-based items | One numeric unit for everything | Stated by the requester |
| Languages | French and English names required on every ingredient | Optional translations | Stated by the requester |
| Hosting | Packaged server deployable on a private VM, a friend's VM or a cloud host | Managed free-tier backend | Stated by the requester; avoids provider lock-in and free-tier pausing |
| Stock changes | Manual entry for shopped, consumed and expiry, pre-filled with defaults | Automatic updates with no confirmation | Stated by the requester |
| Cooking | App suggests the subtraction; user validates or edits it | Silent automatic subtraction | Stated by the requester |
| Units | One unit per ingredient, used in stock, recipes and lists | Conversions between units | Stated by the requester; avoids conversion logic |
| Shelf life | Default configured in the catalog by the admin | Per-household values, public dataset only | Stated by the requester |
| Instances | One instance serves several households | One instance per household | Stated by the requester |
| Sign-in | Login/password or Google | One method only | Stated by the requester; Google needs HTTPS and host setup, so it is optional |
| Backups | Built-in nightly backup with an off-VM copy (proposed) | VM snapshots only, manual backups | Requester asked for advice; pending confirmation |
| Platform | Phone-friendly web app (assumed) | Native apps | No store publishing |
| Household privacy | Private per household (assumed) | Shared recipe pool | Simpler and safer for v1 |
| Nutrition tracking | Out | In | Stated by the requester |
| Store price comparison | Out | In | Stated by the requester |

---

## Research Summary

**Market Context**
Self-hosted tools (Mealie, Tandoor, KitchenOwl) are free and cover recipes, plans and lists, with Mealie building lists from plans; they are Docker-based, which is a useful model for the deployment requirement. Apps with pantry tracking (Cooklist, PantrySmart, Cartplate, KitchenPal) exist, but sharing or planning sits behind paid tiers. No app found plans meals across several households around what is about to expire, though that comes from limited searching. Inventory apps are reportedly abandoned when upkeep outweighs benefit or expiry data is wrong; the evidence is anecdotal.

**Technical Context**
The repository contains no application code, only ECC configuration. A managed free-tier backend was researched first and dropped once the requester asked for a server deployable anywhere (free projects there pause after about a week of inactivity, per third-party summaries). Open-source recipe parsers can import from structured recipe data. Open Food Facts offers free barcode lookup at about 100 reads a minute with a custom User-Agent and data attribution. Sources for default shelf lives and a bilingual starter catalog have not been researched yet.

---

*Generated: 2026-11-29*
*Updated: 2026-11-29 (quantities, bilingual ingredients, deployable server, manual entry with defaults)*
*Updated: 2026-11-29 (single unit per ingredient, admin-configured shelf lives, multi-household instance, sign-in methods, backup proposal)*
*Status: DRAFT - needs validation*
