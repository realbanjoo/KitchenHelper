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
- Google sign-in in v1 - deferred to later by the requester.
- Recipe import from a URL - not for now, by the requester.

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
- [ ] Catalog recipes are written by admins in each ingredient's unit, so units match. Recipe import from a URL is out for now; if added later, imported lines must map to catalog ingredients and units.
- [ ] Household measures per ingredient (tablespoon, teaspoon, cup, yogurt pot) that convert to the ingredient's unit when a user types a custom recipe: v1 or later? They need a source for grams or millilitres per measure for each ingredient.
- [ ] Tools: should optional tools also be suggested on the grocery list, or only required ones (proposal: required only)?
- [ ] Prepared meals: is a single "keeps" default per recipe enough?
- [ ] Which meal types does a plan slot have (cook, eat from stock, bought, eating out)?
- [ ] What are the level steps for items measured by feel (salt, spices, oil)? Proposal: full, a lot left, a bit left, almost empty, out. Does a recipe's "a pinch" lower the level, or only the user's manual choice? The starter recipes assume the manual choice: recipe lines for level ingredients have no quantity, so cooking suggests no level change for them (proposal).
- [ ] Workbook layout for custom ingredients and recipes: proposal is one Excel (.xlsx) file with an ingredients sheet and a recipes sheet, with a row per recipe ingredient line. Should CSV also be offered? The admin catalog export as CSV is useful for versioning in Git, because text files show changes and workbooks don't.
- [ ] Custom "other / not in catalog" ingredients: proposal is one name and a unit chosen by the user, with the admin adding the missing French or English name when merging. What unit choices do users get? At merge the admin sets the conversion; can it only be a multiplying factor within a measure type, or also between types (whole items to grams, levels to amounts)?
- [ ] The starter catalog draft (116 ingredients, 12 recipes and 23 tools) is in `starter-catalog/` and needs the requester's review, especially the shelf lives and recipe quantities, which are rough defaults from general knowledge and not an authoritative source. Which private repository and address will it live in, and how is the read-only access token set up (limited to that one repository)?
- [ ] Admins can see and do everything, including inside every household. How are users told (for example a notice at sign-up)? No admin action log for now.
- [ ] Password reset by email needs an outgoing mail (SMTP) account in the deployment settings, and many VM providers block direct mail sending, so a mail relay is likely needed. The admin-generated reset link fallback is accepted by the requester.
- [ ] Backups: a built-in nightly backup with an off-VM copy, plus admin export and import of the catalog as files, is proposed. Should the catalog export also be pushed automatically to a private Git repository? How are updates applied?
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

Every catalog ingredient has both a French and an English name, and the app requires both before an admin can save it. Custom "other / not in catalog" items added by users need only one name (proposal); the admin supplies the missing name when merging the item into the catalog. The interface is available in both languages.

### Catalog and custom items (decided by the requester)

- The catalog (ingredients and recipes) is shared by the whole instance and owned by admins. There can be several admins.
- Catalog recipes are written by admins in the units of the catalog ingredients, so units match.
- Regular users cannot edit the catalog. They can add custom ingredients, recipes and tools ("other / not in catalog"), visible only to their household.
- Admins can edit custom entries and merge them into the catalog; households then use the catalog version. When a merge changes the unit, the admin sets how to convert the household's existing stock and recipes.
- Admins can export and import the catalog as files. Any user can import and export their household's custom ingredients and recipes as a workbook (Excel file); only an admin can apply anything to the catalog.
- Each catalog ingredient's definition holds its default shelf life and default storage location (fridge, cellar, freezer, etc.), set by the admin.
- Any user can create a household and belong to several. The creator is its moderator by default. Moderators can invite others by link (valid for 24 hours), remove members, promote members to moderator and demote moderators. A household always has at least one moderator. Only admins can block users.
- Admins can see and do everything, in every household and in the catalog, including assigning a moderator, promoting other admins, blocking users and deleting households (empty households are deleted by an admin for now).
- Admins are seeded at deployment and must change their password at first login.
- The starting catalog (ingredients, then recipes) is imported at seeding from CSV files in a private GitHub repository (the latest version, not pinned), using an access token the requester sets up in the deployment settings.
- Catalog recipes may only use catalog ingredients. Only users' custom recipes can use custom "other / not in catalog" ingredients. A custom recipe can be merged into the catalog only once all its ingredients are catalog ingredients, so an admin merges the custom ingredients first. Seeding rejects and reports a catalog recipe that refers to an unknown ingredient.
- Ingredients that are always at hand, such as water, are catalog ingredients flagged as always available: they appear in recipes but never on grocery lists, never as missing, and are never subtracted from stock.
- A recipe line can carry an optional display measure next to its quantity in the ingredient's unit (for example 3 yogurt pots next to 225 g of flour). Stock calculations use only the quantity in the ingredient's unit; the display measure scales with the portions and helps the cook where a household measure is the point of the recipe.

### Tools and prepared meals (decided by the requester)

- **Tools**: a catalog of kitchen tools with French and English names and a starter list, managed by admins like ingredients. Tools are kept generic (a pan, a pot, a blender) instead of listing every variant, so there are no alternative groups. Each household keeps its own list of the tools it owns: owned or not, with no counts and no storage location for now. Users can add custom tools, which admins can merge into the catalog.
- **Tools in recipes**: each recipe lists the tools it needs, each marked required or optional. A missing tool only warns and never blocks a recipe. Planning shows which planned recipes need a tool the household doesn't own, and missing tools are suggested in a separate "tools" section of the grocery list.
- **Meal prep output**: cooking a planned meal prep session produces prepared meals (portions), stored in the fridge by default, with an expiry suggested from the recipe's "keeps" days. Prepared meals are inventory items: they can be planned as meals, eaten, moved to the freezer by hand, and discarded. The number of portions defaults to the recipe's servings and the cook confirms or edits it. Portions can be split between locations, because each stock line has its own location and expiry; the new expiry is entered by hand.
- **Bought meals**: a meal can be bought instead of cooked (ready meal, deli or takeaway). It needs no ingredients and is entered as free text (name, portions, location, expiry). The household keeps a personal list of dishes it has bought before for quick re-entry; there is no shared catalog of bought dishes. A ready meal bought in a shop goes on the grocery list and joins inventory as a prepared meal once bought; eating out is a planned meal that is not cooked.
- **Reusing something cooked**: stock is one model of lines (an ingredient, a prepared dish or a bought dish, each with quantity or portions, location and expiry). Unplanned reuse: when confirming what was used, the cook can add any stock line that isn't in the recipe, such as leftover rice. Planned reuse (phases 5 and 6): cooked things are ordinary ingredients (cooked rice, cooked pasta, a sauce), so a recipe uses them exactly like any other ingredient, taken in expiry order with the rest of that ingredient's stock; there is no link between recipes. When the grocery list is consulted, a need is matched against stock and against cooked future stock (what the plan will produce); only what remains is missing. Cooked staples are catalog ingredients, and the cook can also enter leftovers by hand.

### Manual entry with defaults (decided by the requester)

Nothing updates inventory silently. Three kinds of entry are made by hand, and each is pre-filled with a suggestion for every ingredient:

- **Shopped**: quantity (a typical pack size), storage location and expiry date (defaults from the ingredient's definition).
- **Consumed**: when a meal is cooked, the app suggests the subtraction (the recipe's amount for the portions cooked, or one level step down for level items); the user validates or edits it before it is applied.
- **Expiry dates and storage location**: suggested from the default shelf life and storage location (fridge, cellar, freezer, etc.) the admin set in the ingredient's definition; both editable at any time. The location list is fixed for now (fridge, freezer, cellar, pantry). Moving an item (for example freezing or unfreezing it) is entered by hand, with its new expiry.

A user can accept a default in one tap or change it. Defaults are the main answer to the research finding that apps get abandoned when entry is too much work.

### Core Capabilities (MoSCoW)

Priorities below are proposals except where marked as stated by the requester.

| Priority | Capability | Rationale |
|----------|------------|-----------|
| Must | One instance serving several households, each private, with login/password sign-in and password reset by email; any user can create a household and belong to several; moderators (the creator by default) invite by link valid for 24 hours, remove members, and promote or demote moderators, always keeping at least one; only admins can block users | Stated |
| Must | Several admins who can see and do everything, including editing the shared catalog, default shelf lives and storage locations, assigning moderators, promoting other admins, blocking users and deleting households (empty ones included) | Stated |
| Must | Admin seeded at deployment with a forced password change at first login; starter catalog imported from a CSV on GitHub at seeding | Stated |
| Must | Users add custom "other / not in catalog" ingredients and recipes for their household; admins edit them and merge them into the catalog | Stated |
| Must | Admin import and export of the catalog as files | Stated |
| Must | Any user imports and exports custom ingredients and recipes as a workbook (Excel file); only admins can apply changes to the catalog | Stated |
| Must | Built-in nightly backup with a documented off-VM copy and restore | Proposed after the requester asked for advice |
| Must | Ingredient and recipe catalog with French and English names on every catalog ingredient | Stated; the base for matching everything else |
| Must | French and English interface | Stated |
| Must | Quantities as weight or volume, whole items or levels | Stated |
| Must | Inventory with manual quantity and expiry entry, with default suggestions | Stated |
| Must | Manual entry of shopped and consumed ingredients, pre-filled | Stated |
| Must | Recipes and a weekly meal plan, including meal prep sessions | Stated |
| Must | Tool catalog (with starter list) and a tool list per household; recipes list the tools they need; a missing tool warns in planning (never blocks) and is suggested on the grocery list | Stated |
| Must | Prepared meals: cooking produces portions stored in the fridge with a suggested expiry; meals can also be bought | Stated |
| Must | When confirming a cooked meal, the cook can add stock lines that aren't in the recipe (for example leftover rice) | Agreed recommendation |
| Must | Grocery list generated from the plan minus inventory | Stated: groceries consider planned meals and inventory |
| Must | Server that deploys in one step on a private VM, a friend's VM or a cloud host | Stated |
| Should | "Use what expires soon" recipe and plan suggestions | Stated: inventory is used to optimise meal prep |
| Should | Discard logging | Needed to measure food waste |
| Should | Display measure on recipe lines (for example 3 yogurt pots next to 225 g) | Requested: where a household measure is the point of the recipe |
| Should | Cooked things used like any ingredient, in expiry order; the grocery list matches needs against stock and cooked future stock | Reuse of something cooked (phases 5 and 6), simplified by the requester on 2026-12-01: no links between recipes |
| Could | Barcode scanning for adding items | Reduces entry effort. Open Food Facts is free but mostly branded products, not generic foods, so it is a later optional improvement (server-side lookup, import on first use, attribution), after the catalog and offline phases |
| Could | Offline use of lists | Useful in stores |
| Could | Household measures per ingredient (tablespoon, cup, yogurt pot) that convert to the ingredient's unit when typing a custom recipe | Option raised; decide later |
| Won't | Nutrition tracking | Out of scope (stated) |
| Won't | Store price comparison | Out of scope (stated) |
| Won't | Recipe sharing between households | Deferred; privacy first |
| Won't | Google sign-in (v1) | Deferred to later by the requester |
| Won't | Recipe import from a URL (for now) | Deferred by the requester |

### MVP Scope

Proposed: one household can sign in on a server deployed from the packaged setup, keep a catalog of ingredients (with both names) and recipes, record inventory with default-assisted shopped, consumed and expiry entries, plan a week of meals, get a grocery list of what is missing, and see items nearing expiry. That is the smallest loop that tests the hypothesis. Several households and the suggestion features follow once the loop works for one.

### User Flow

1. Add ingredients (both names) and recipes.
2. Add what's in the kitchen: quantity and expiry arrive pre-filled.
3. Plan the week, including a meal prep session.
4. Open the grocery list: everything the plan needs that inventory doesn't cover.
5. Shop, confirm what you bought (defaults pre-filled); it joins inventory.
6. Cook, confirm what you used (defaults pre-filled); it leaves inventory, and the prepared portions go to the fridge. Some meals are bought instead.
7. Items near expiry are surfaced when planning the next week.

---

## Technical Approach

**Feasibility**: HIGH

**Architecture Notes**
- Server packaged as containers with one command to start, configured through environment variables, so it runs the same on a private VM, a friend's VM or a cloud host.
- No dependency on a specific cloud provider or managed service. Sign-in, database and file storage run inside the deployment.
- Login/password sign-in with password reset by email, which needs an outgoing mail (SMTP) account in the deployment settings; admins can also generate a reset link by hand. Google sign-in is deferred to later (it needs a stable HTTPS address and a Google developer app).
- Users import and export custom items as an Excel workbook, read as values only (formulas and macro-enabled files are rejected). Catalog export and import for admins also use CSV files, so a catalog can be kept under version control (for example in a private Git repository) and used to seed a new instance.
- All persistent data in one place (a database volume), so backups and moves between hosts are simple. A built-in scheduled job writes dated backup files there for copying off the VM (proposed).
- One instance serves several households; each household is a separate data space, a person can belong to several, any user can create one, its moderators (the creator by default) invite others by link valid for 24 hours, remove members and manage who is a moderator (there is always at least one), and admins can see and do everything, including blocking users and managing the shared catalog. Users' custom entries stay inside their household until an admin merges them.
- Phone-friendly web app (installable), served by the same deployment.
- Tools follow the same pattern as ingredients: a bilingual catalog seeded from CSV, custom entries per household, admin merge. A household's tools are a simple owned list.
- Prepared meals are inventory items (portions, location, expiry) that record the recipe they came from when there is one. Their ingredients are not tracked individually after cooking. Stock is one model of lines: an ingredient, a prepared dish or a bought dish, each with quantity or portions, location and expiry. Component lines (a recipe using portions of another recipe) come later and must not loop.
- Quantity model with three measure types (weight or volume, whole items, level). Each ingredient has exactly one unit used everywhere, so there is no conversion logic.
- Every ingredient stores a French and an English name; required on create.
- Default suggestions (pack size, shelf life, storage location) are data attached to catalog ingredients, set by the admin. The consumption suggestion comes from the recipe and the portions cooked.
- Optional later: free barcode lookup (Open Food Facts, which needs attribution and a custom User-Agent). Recipe import from a URL is out for now.
- Seeding at deployment: an admin account is created from the deployment settings (initial password supplied there, never in code, and changed at first login), and the starter catalog (ingredients first, then recipes that refer to them by key) is loaded from the latest CSV files at a configured address in a private GitHub repository, using a read-only access token supplied in the deployment settings (never in code). Each ingredient row has a stable key, so repeated seeding adds new rows and leaves existing ones alone. A recipe that refers to an unknown ingredient is rejected and reported. Seeding can be repeated safely and never overwrites existing entries. The deployment therefore needs outbound access to GitHub.
- HTTPS and a domain name are left to the host (a reverse proxy in front); the docs should show a worked example.

**Technical Risks**

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Recipes written in other units (cups, tablespoons) don't fit the ingredient's single unit | H | Design spike on mapping; review step when typing or importing a recipe; admin chooses the unit per ingredient |
| Defaults are wrong (bad shelf life) and users stop trusting dates | H | Admin owns shelf lives; defaults are only suggestions users can edit; admin adjusts the catalog when corrections pile up |
| Inventory drifts because manual entry is too much work | H | Pre-filled defaults, one-tap confirm, measure how often defaults are accepted |
| Deployment is harder than expected for friends | M | One-command start, a documented clean-VM test, same setup for local, VM and cloud |
| Data loss on a lightly administered VM | M | Built-in nightly backup, copy kept off the VM, restore tested in phase 1 |
| No managed provider means the app owns sign-in and security, and one instance now serves several households | M | Use a proven library; Google sign-in deferred; review sign-in and household isolation before sharing the instance |
| Password reset emails don't arrive from a VM | M | Mail relay account set in the deployment settings; admin-generated reset link as a fallback |
| Invite links leak and let strangers join a household | M | Links expire after 24 hours; moderators can remove a member who joined by mistake; household members can see who joined |
| Workbook imports bring in malformed data, hostile files (macros, oversized or booby-trapped archives) or formulas; CSV exports opened in a spreadsheet can also run formulas | M | Accept .xlsx only, reject macro-enabled files, cap file size, read cell values only and ignore formulas; validate with a preview and row errors; write text cells as text in workbooks; escape cells starting with = + - @ in CSV exports |
| Admins can see all households' private data | M | Tell users plainly; keep the number of admins small; no admin action log for now (requester decision) |
| Merging a custom item into the catalog changes its name or unit under a household's existing stock and recipes | M | Merge tool lists affected entries; the household's quantities are kept; when the unit changes the admin sets the conversion, shown as a preview, before the merge applies |
| Catalog completeness: both names required slows users down | M | Large starter catalog with both names; app suggests but never fills a name silently |
| Seeding the starter catalog fails (GitHub unreachable, bad CSV rows, expired token) or a bad commit in the catalog repository reaches new deployments (the latest version is used, not a pinned one) | M | Validate rows and report errors; seeding never overwrites existing entries; the app starts without the catalog if the fetch fails, and an admin can retry or import a file; the token is read-only and limited to that repository |
| The seeded admin password leaks or stays at its initial value | M | Initial password comes from the deployment settings, never from code; forced change at first login |
| A default "keeps" duration for a prepared dish is too long and someone eats food that has gone off | M | Cautious defaults, shown as suggestions the user can shorten; wording that the default is not a safety guarantee |
| Maintaining a tool list is one more chore | M | Starter list is ticked off in one screen; tools are optional for planning and only warn |

---

## Implementation Phases

<!--
  STATUS: pending | in-progress | complete
  PARALLEL: phases that can run concurrently (e.g., "with 3" or "-")
  DEPENDS: phases that must complete first (e.g., "1, 2" or "-")
  PRP: link to generated plan file once created
-->
Plans are archived: each file named in the PRP Plan column was removed from the tree and is in git history at commit `7fce456` under `docs/prp/plans/` (and `docs/prp/plans/completed/`). Later plans (desktop layout, stock table, refactoring points) were removed the same way: `git log --diff-filter=D --name-only -- docs/prp/plans/` finds the commit. Run `git show <commit>^:docs/prp/plans/<file>` to read one. Reports stay in `docs/prp/reports/`.

| # | Phase | Description | Status | Parallel | Depends | PRP Plan |
|---|-------|-------------|--------|----------|---------|----------|
| 1 | Foundation and deployment | Packaged server, login/password sign-in with email reset, seeded admin, several admins, households, French/English, bilingual catalog loaded from GitHub CSV, quantity model, catalog import/export, nightly backup | complete | - | `docs/prp/reports/kitchenhelper-foundation-deployment-report.md` | `kitchenhelper-foundation-deployment.plan.md` |
| 2 | Inventory | Stock with measures, expiry dates, manual shopped/consumed entry with defaults, discard logging | complete | with 3 | 1 | `docs/prp/reports/kitchenhelper-inventory-report.md` |
| 3 | Recipes | Recipe catalog, manual entry, ingredients linked to the catalog | complete (workbook import/export is a follow-up) | with 2 | 1 | `kitchenhelper-recipes.plan.md`, report `docs/prp/reports/kitchenhelper-recipes-report.md` |
| 4 | Meal plan | Running plan including meal prep sessions, cooked entry pre-filled from the recipe | complete | - | 2, 3 | `kitchenhelper-meal-plan.plan.md`, report `docs/prp/reports/kitchenhelper-meal-plan-report.md` |
| 5 | Grocery list | List generated from plan minus inventory, shopped entry pre-filled | complete | - | 4 | `docs/prp/reports/kitchenhelper-grocery-list-report.md` |
| 6 | Smart suggestions | Use-what-expires-soon suggestions for recipes and planning, matching needs against cooked future stock | complete (food model F1-F3: PRs #33, #34 and the buy-food PR) | with 7 | 5 | `kitchenhelper-smart-suggestions.plan.md`, `kitchenhelper-food-model.plan.md`, reports `docs/prp/reports/kitchenhelper-food-model-f1-report.md`, `-f2-report.md`, `-f3-report.md` |
| 6c | No planned buy | People plan cooking only; the grocery list comes from the plan and stock, purchases enter stock only by recording shopping (live or later); the buy plan item is removed | complete | - | 6 | `kitchenhelper-no-planned-buy.plan.md` |
| 7 | Polish and operations | Offline lists, backups guide, optional barcode scanning | partly complete (offline lists and hardening done; Git push and barcode scanning deferred) | with 6 | 5 | `kitchenhelper-offline-and-hardening.plan.md`, report `docs/prp/reports/kitchenhelper-offline-and-hardening-report.md`; full offline mode (plan `kitchenhelper-full-offline.plan.md`, report `docs/prp/reports/kitchenhelper-full-offline-report.md`) |
| 8 | Catalog curation | Admins edit custom entries and merge them into the catalog | complete | with 4-7 | 3 | `kitchenhelper-catalog-curation.plan.md` |
| 9 | Everything offline | Add stock, plan, recipes, custom foods and tools work offline and show as not sent yet; only catalogs and account management need a connection | complete (E1 to E4; not yet verified on a real phone) | after 8 | 7 | `kitchenhelper-offline-everything.plan.md`, report `docs/prp/reports/kitchenhelper-offline-everything-report.md` |

### Phase Details

**Phase 1: Foundation and deployment**
- **Goal**: A server anyone can start on their own machine, with sign-in, private households and both languages.
- **Scope**: Containerized setup with one start command, login/password sign-in with password reset by email, an admin seeded at deployment who must change the password at first login, several admins who edit the catalog and default shelf lives, a starter catalog of ingredients and tools imported from CSV files on GitHub at seeding, catalog import and export, household creation by any user, membership in several households, household moderators (always at least one), 24-hour invitation links, admin access to everything and blocking of users, nightly backup with a tested restore, French and English interface, ingredient catalog requiring both names with a starter set, the quantity model with its three measure types, default-suggestion data design.
- **Success signal**: Someone other than the author follows the docs on a clean VM and has a running instance with the starter catalog loaded and can restore a backup onto a second VM; two test households cannot see each other's data; the interface switches between French and English.

**Phase 2: Inventory**
- **Goal**: A household can record what it has and when it expires, quickly.
- **Scope**: Add, edit and remove stock in any of the three measure types, including custom "other / not in catalog" items; prepared meals as portions with a location and expiry, including bought meals entered as free text with a personal list of dishes bought before; the household's tool list; shopped and consumed entries pre-filled with defaults; expiry suggestions; a view sorted by expiry; discard logging.
- **Success signal**: Entries can be confirmed in one tap, and expiring items stand out.

**Phase 3: Recipes**
- **Goal**: A household can keep a recipe catalog tied to the ingredient catalog.
- **Scope**: Admin-written catalog recipes (the starter recipes are loaded at seeding) and users' custom recipes, with ingredients (amounts in the ingredient's own unit, plus an optional display measure such as 3 yogurt pots), steps and servings; catalog recipes may only use catalog ingredients; each recipe lists the tools it needs and how many days the prepared dish keeps; workbook import and export of custom recipes and ingredients for all users (applying anything to the catalog stays admin-only).
- **Success signal**: A recipe's ingredients match catalog entries, in either language.

**Phase 4: Meal plan**
- **Goal**: A household can plan a week and see whether inventory covers it.
- **Scope**: One running plan (no weeks, days or times: what to cook and for how many portions), meal prep sessions, a cooked entry pre-filled with the recipe's amounts that also produces prepared meals in the fridge (portions confirmed or edited by the cook, splittable between locations) and lets the cook add other stock lines that were used, meals eaten from stock, bought meals, shortfall and missing tools shown per meal.
- **Success signal**: Confirming a cooked meal updates inventory with the amounts the cook agreed to.

**Phase 5: Grocery list**
- **Goal**: The grocery list reflects the plan and the inventory.
- **Scope**: Generate the list from planned meals minus stock, kept up to date live as the plan and the stock change, merge duplicates, include bought meals, list missing tools in a separate section, confirm what was bought with default quantity and expiry.
- **Success signal**: A full loop of plan, shop and cook leaves inventory matching what really happened.

**Phase 6: Smart suggestions**
- **Goal**: Inventory drives what to cook.
- **Scope**: Suggest recipes that use items near expiry; flag plan changes that would avoid waste; match needs against cooked future stock (what the plan will produce) without any link between recipes, so a planned cooked thing is not reported as missing.
- **Success signal**: Suggestions appear for items expiring soon and are judged useful by the friends.

**Phase 7: Polish and operations**
- **Goal**: Cut data entry effort and make the server easy to keep running.
- **Scope**: Offline lists, update guide and off-site backup guide, optional scheduled push of the catalog export to a private Git repository, optional barcode scanning.
- **Success signal**: Lists work in a store with a poor connection; an admin can follow the guides to update the app and copy a backup off the VM.

**Phase 8: Catalog curation**
- **Goal**: The catalog grows from what households actually use.
- **Scope**: Admin view of custom ingredients, recipes and tools added by users, editing, merging into the catalog (with the missing French or English name and the unit; a custom recipe only once all its ingredients are in the catalog), and, when the unit changes, the conversion the admin sets for the household's existing stock and recipes.
- **Success signal**: A custom item merged into the catalog keeps the household's quantities (converted by the admin's rule if the unit changed) and appears with both names.

### Parallelism Notes

Phases 2 and 3 can run together once the foundation exists: inventory and recipes share only the catalog. Phases 6 and 7 can run together after the grocery list, since suggestions and import don't depend on each other. Phase 8 only needs recipes and custom items, so it can run alongside phases 4 to 7.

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
| Shelf life and location | Default shelf life and storage location set in each ingredient's definition by the admin | Per-household values, public dataset only | Stated by the requester |
| Households | Any user creates one and can belong to several; moderators (creator by default) invite by 24-hour link, remove members, promote and demote, always at least one moderator | Admin-created households, one per person | Stated by the requester |
| Admin powers | Admins can see and do everything | Admins limited to the catalog | Stated by the requester |
| Import/export format | Excel workbook for users; CSV also for the admin catalog export; applying to the catalog is admin-only | CSV only | Requester prefers a workbook if easier; the risk changes in kind (see risks), it isn't removed |
| Blocking | Only admins can block users | Moderators can block | Stated by the requester |
| Admin log | None for now | Log of admin actions | Stated by the requester |
| Admin accounts | Seeded at deployment, forced password change at first login; admins assign moderators, promote other admins and delete households (empty ones included) | Self-registered first admin | Stated by the requester |
| Starter catalog | Imported at seeding from the latest CSV files (ingredients, tools and recipes) in a private GitHub repository; first draft of ingredients and recipes in `starter-catalog/` for the requester to improve | Pinned version; entered by hand; bundled with the app | Stated by the requester |
| Recipe import from a URL | Not for now | Admin-only import | Stated by the requester |
| Catalog recipe ingredients | Catalog recipes use only catalog ingredients; custom recipes may use custom ones | Custom ingredients allowed in catalog recipes | Stated by the requester |
| Water and similar | Catalog ingredient flagged always available | Free text in steps only | Stated by the requester |
| Measuring aids | Display measure on recipe lines now; household measures per ingredient later | Free-text notes only | Requested; see open questions |
| Tools | Bilingual tool catalog with starter list, an owned-tools list per household, tools listed per recipe, a missing tool warns and is suggested on the grocery list | No tool tracking; blocking recipes with missing tools | Stated by the requester; no storage location for now |
| Prepared meals | Cooking produces portions stored in the fridge by default, with an expiry from the recipe's keeps days | Ingredients only, no leftovers | Stated by the requester |
| Bought meals | A meal can be bought instead of cooked; bought ready meals join inventory as prepared meals, entered as free text with a personal list of dishes bought before | Cooked meals only; a shared catalog of bought dishes | Stated by the requester; free text agreed |
| Equivalent tools | Generic tools (a pan, a pot, a blender), no alternative groups, owned or not owned | Alternative groups; tool counts | Stated by the requester |
| Prepared meal portions | Default is the recipe's servings, edited by the cook; splittable between locations | Fixed portions | Recommendation agreed by the requester |
| Reusing cooked food | Cooked things are ordinary ingredients used by expiry order with the rest of the stock; no links between recipes; the grocery list matches stock plus cooked future stock (phases 5 and 6); leftovers can be entered by hand at cooking time | Component lines pointing to other recipes | Requester decision 2026-12-01, simplifying the earlier recommendation |
| Technology stack | Python 3.13, Django 5.2 LTS, SQLite (WAL) with a database URL setting for Postgres later, server-rendered pages, Docker Compose | Node/Next.js, FastAPI, Postgres from the start | Proposed in the Phase 1 plan; Django covers sign-in, password reset, translations and the admin site; SQLite keeps deployment and backup simple; confirmed by the requester after comparing Rails, Laravel, TypeScript, FastAPI and PocketBase |
| Code quality safeguards | Type checking (mypy with Django stubs), CI on every push, written conventions before the first feature, code and security review before each commit | Tests and linting only | Requested for the best results from coding agents |
| Stock model | Stock is a set of lines (lots), each with its own location and expiry; using stock takes from the earliest-expiring line; amount lines at zero are removed, level lines stay at "out" | One total per ingredient | Proposed in the Phase 2 plan; keeps expiry accurate and lets Phase 5 treat "out" as "needs buying" |
| Custom item units | A custom item has one name and one of the four measure types; the unit follows from the type; the admin fixes names and conversions at merge | Free-form units | Phase 2 plan, taking the PRD's own proposal |
| Expiring soon | Within 3 days (a constant) | Per-ingredient thresholds | Phase 2 plan; easy to change |
| Household navigation | A section tab bar (Stock, Tools, Members; Recipes, Plan and Groceries to come), at the bottom on phones; the household card opens Stock | Single page per household | Phase 2 plan, from the UX review |
| Grocery list | Not stored: derived from the plan and the stock on every request (live by construction); sections To buy, Running out, Tools; after shopping one review page pre-filled with pack-size quantities, place and expiry, validated or edited by the user, applied in one transaction; planned "buy food" items are lines of To buy and are finished when the food is bought; planned cooked output is matched against needs (Phase 6b) | A stored list synced by signals; one confirmation per item | Proposed in the Phase 5 plan from the requester's flow: the missing go on the list live, the user validates what was bought |
| Navigation (Phase 5) | Stock, Recipes, Plan, Groceries, More; Tools and Members become sub pages of More | Merging Tools into Stock; a drawer | Requester decision 2026-12-01 (option A): six tabs do not fit on a phone |
| Food model (Phase 6b) | One `Food` type replaces catalog ingredients, household custom ingredients and prepared dishes (measures weight, volume, count, portions, level; catalog or household-owned); every recipe takes food lines and produces a food (catalog recipes use catalog foods only); the plan can cook, meal prep, buy any food or eat food from stock; planned meal prep output counts as future stock | Separate ingredient, custom ingredient and dish types; an optional output amount on recipes | Requester decisions 2026-12-02: all recipes input food and output food; buy food as a plan item; food visible everywhere; the catalog is complete and updated with the new file formats; no backward compatibility for now (existing household data on deployed instances is discarded) |
| Default acceptance metric | Each shopped entry records whether the default was accepted unchanged | Not measured | Needed for the PRD success metric |
| Recipe model | One recipe model: catalog recipes (key, both names) and household custom recipes (one name, single language); catalog recipes load whole from four CSV files and only if every line is valid; users copy a catalog recipe to change it | Separate models; partial recipes at seeding | Proposed in the Phase 3 plan |
| Recipe lines | The ingredient is typed and resolved by name (either language, accents ignored); the amount is always in the ingredient's own unit; level ingredients have no amount; scaling by servings is display only | Pick lists only; stored scaled amounts | Proposed in the Phase 3 plan, from the PRD quantity model |
| Workbook for users | One `.xlsx` with Ingredients, Recipes, Lines, Steps and Tools sheets; read-only parsing with size limits and `defusedxml`; formulas never evaluated; imports create custom items for the household only | CSV for users; applying to the catalog | Proposed in the Phase 3 plan, taking the PRD's own proposal |
| Meal plan model | One running plan per household, no weeks, days, times, slots or recurrence: one `PlanEntry` per planned item (recipe and portions); kinds cook and meal prep only (buy and eat-from-stock were removed: shopping is recorded on the grocery list, eating a stored dish is Use on its stock line); cooked items move to a short "Recently done" list; eating out dropped | Day and slot calendar; a week per page | Requester decisions 2026-12-01: plan what to cook and for how many portions; planning is neither weekly nor recurrent |
| Plan shortfall | A running balance over the week in date and slot order, so two meals cannot count the same stock; stock is not reserved | Independent per-meal check; reserving stock | Proposed in the Phase 4 plan |
| Cooking | First-in expiry order across lines; takes what exists and never blocks; level ingredients step down only if the cook ticks it; prepared portions default to all (meal prep) or none (cook) and are splittable | Block when stock is short; automatic level step | Proposed in the Phase 4 plan |
| Prepared meal source | A nullable `source_recipe` on the stock line, copied when a line is split | Separate link table | Proposed in the Phase 4 plan |
| Sign-up | Self-service sign-up only through a household invitation link; admins can also create accounts | Open registration | Confirmed by the requester |
| Invitation links | Single use, valid 24 hours | Reusable until they expire | Confirmed by the requester |
| Sign-in identifier | Email address | Separate username | Confirmed by the requester |
| Blocked users | Keep their household memberships | Removed from households | Confirmed by the requester |
| Catalog repository | Private repository holding all six catalog files at a configurable path | Fixed path; files bundled with the app | Confirmed by the requester |
| Storage movement | Freezing and unfreezing entered by hand; fixed location list | Automatic shelf-life change, configurable locations | Stated by the requester, for now |
| Instances | One instance serves several households | One instance per household | Stated by the requester |
| Sign-in | Login/password with password reset by email; Google later | Google in v1 | Stated by the requester; Google needs HTTPS and host setup |
| Backups | Built-in nightly backup with an off-VM copy (proposed) | VM snapshots only, manual backups | Requester asked for advice; pending confirmation |
| Catalog ownership | Shared catalog owned by several admins; users cannot edit it | Every user edits the catalog | Stated by the requester |
| Custom entries | Users add custom ingredients and recipes; admins merge them into the catalog | Users only pick from the catalog | Stated by the requester |
| Catalog backup | Admin export and import as files; optional push to a private Git repository (proposed) | Database backup only | Requester asked whether GitHub can be used |
| Password reset | Email reset link, with an admin-generated link as fallback | Email only | Stated by the requester |
| Merge unit changes | Admin sets the conversion at merge time | Automatic guess; block merges that change the unit | Stated by the requester |
| Platform | Phone-friendly web app (assumed) | Native apps | No store publishing |
| Household privacy | Private per household (assumed) | Shared recipe pool | Simpler and safer for v1 |
| Nutrition tracking | Out | In | Stated by the requester |
| Store price comparison | Out | In | Stated by the requester |

---

## Research Summary

**Market Context**
Self-hosted tools (Mealie, Tandoor, KitchenOwl) are free and cover recipes, plans and lists, with Mealie building lists from plans; they are Docker-based, which is a useful model for the deployment requirement. Apps with pantry tracking (Cooklist, PantrySmart, Cartplate, KitchenPal) exist, but sharing or planning sits behind paid tiers. No app found plans meals across several households around what is about to expire, though that comes from limited searching. Inventory apps are reportedly abandoned when upkeep outweighs benefit or expiry data is wrong; the evidence is anecdotal.

**Technical Context**
The repository contains no application code, only ECC configuration. A managed free-tier backend was researched first and dropped once the requester asked for a server deployable anywhere (free projects there pause after about a week of inactivity, per third-party summaries). Open-source recipe parsers exist if URL import is added later; it is out for now. Open Food Facts offers free barcode lookup at about 100 reads a minute with a custom User-Agent and data attribution. Sources for default shelf lives and a bilingual starter catalog have not been researched yet.

---

*Generated: 2026-11-29*
*Updated: 2026-11-29 (quantities, bilingual ingredients, deployable server, manual entry with defaults)*
*Updated: 2026-11-29 (single unit per ingredient, admin-configured shelf lives, multi-household instance, sign-in methods, backup proposal)*
*Updated: 2026-11-29 (Google sign-in deferred, admin-owned catalog with custom user entries and merging, password reset by email, catalog import/export)*
*Updated: 2026-11-29 (admin reset link accepted, admin sets conversion when a merge changes the unit)*
*Updated: 2026-11-29 (multiple households per person with invite links, workbook import/export for all users, shelf life and storage location per ingredient)*
*Updated: 2026-11-29 (admins see and do all, household moderators, 24-hour invites, CSV import/export, fixed location list)*
*Updated: 2026-11-29 (member removal, admin-only blocking, always one moderator, workbook import/export, no admin log)*
*Updated: 2026-11-29 (seeded admin with forced password change, starter catalog from a GitHub CSV, admins assign moderators and delete households, no URL import)*
*Updated: 2026-11-29 (admins can promote admins, empty households deleted by admins, starter catalog from the latest CSV in a private repository, draft in starter-catalog/)*
*Updated: 2026-11-29 (starter recipe catalog added to starter-catalog/)*
*Updated: 2026-11-29 (water and always-available ingredients, catalog recipes limited to catalog ingredients, display measures on recipe lines)*
*Updated: 2026-11-29 (tool catalog and household tool lists, prepared meals in the fridge, bought meals)*
*Updated: 2026-11-30 (missing tools warn and are suggested on the grocery list)*
*Updated: 2026-11-30 (generic tools instead of alternative groups, prepared and bought meal portions, reuse of cooked food, cooked staples)*
*Updated: 2026-11-30 (Phase 1 plan written, stack proposed)*
*Updated: 2026-11-30 (private catalog repository also holds the recipe files; recipes load from Phase 3)*
*Updated: 2026-11-30 (sign-up, invitation, sign-in, blocking and catalog repository assumptions confirmed)*
*Updated: 2026-11-30 (Django stack confirmed; type checking, CI and written conventions added to the plan)*
*Updated: 2026-11-30 (Phase 2 inventory plan written; stock lines, custom item units, expiry threshold, tab bar and acceptance metric proposed)*
*Updated: 2026-11-30 (Phase 2 inventory complete)*
*Updated: 2026-11-30 (Phase 3 recipes built)*

*Updated: 2026-12-01 (Phase 4 meal plan plan written; one running plan without weeks, days or slots; cooking never blocks)*

*Updated: 2026-12-01 (Phase 4 meal plan built)*

*Updated: 2026-12-01 (Phase 5 grocery list plan written; navigation with a More tab)*
*Status: DRAFT - needs validation*
