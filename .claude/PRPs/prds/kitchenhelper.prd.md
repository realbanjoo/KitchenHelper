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

A web app, installable on phones, for a small group of friends where each household has one shared kitchen. Ingredients, recipes, the meal plan and the grocery list are all linked: buying groceries adds to inventory, cooking a planned meal subtracts from it, the meal plan generates the grocery list from what is missing, and inventory with expiry dates drives what to cook. We build rather than adopt because no free tool links all of these, and friends shouldn't have to run or maintain a server.

## Key Hypothesis (proposed, needs confirmation)

We believe an integrated inventory, recipe, meal-plan and grocery list that updates stock automatically will reduce food waste and keep inventory matching reality for a small group of friends' households.
We'll know we're right when, after 8 weeks of use, households report TBD% fewer thrown-away items than their baseline and a spot check of stock against the real fridge and pantry matches TBD% of items. Targets TBD - need a baseline first.

## What We're NOT Building

- Nutrition tracking - explicitly out of scope by the requester.
- Store price comparison - explicitly out of scope by the requester.
- Public launch, billing, ads or growth features - the audience is the requester's friends.
- Native app-store apps - a phone-friendly web app is enough (assumption, default accepted by omission).
- Recipe sharing between households - households are private in v1 (assumption).
- Barcode scanning in v1 - possible later; manual entry plus catalog search first (assumption).

## Success Metrics

| Metric | Target | How Measured |
|--------|--------|--------------|
| Food thrown away per household | TBD - baseline needed | Self-logged discard events versus a two-week baseline |
| Inventory accuracy | TBD - baseline needed | Periodic spot check of app stock against the real kitchen |
| Weekly active households | TBD, proposed: all friend households active weekly after 8 weeks | Usage events |
| Items added without manual stock entry | TBD | Share of inventory changes produced by buying or cooking rather than hand edits |

## Open Questions

- [ ] MVP scope, must-haves and hypothesis targets are proposals, not confirmed by the requester.
- [ ] How are units and quantities handled? ("2 onions", "200 g flour", "a pinch of salt"). Needs a design spike before the schema is fixed.
- [ ] Is the ingredient catalog one shared global catalog, or per household with shared defaults? Who can add or edit entries?
- [ ] How are catalog entries translated between French and English, and what happens to user-created entries that exist in one language only?
- [ ] Does one project with row-level security per household work within the free hosting tier's limits? Needs a technical spike.
- [ ] How is the free tier's pause-after-inactivity behaviour handled (keep-alive request or accept a manual restart)?
- [ ] Households: can a person belong to more than one? Who is the household admin?
- [ ] Does cooking always subtract the planned amounts, or can the cook adjust what was really used?
- [ ] How much manual entry per week will users tolerate? Not measured.

---

## Users & Context

**Primary User**
- **Who**: The requester and their friends, each with a household of one or more people.
- **Current behavior**: Manage inventory, recipes, plans and lists manually, since paid tools aren't an option.
- **Trigger**: Planning the week's meals or shopping, and discovering food that has gone off.
- **Success state**: The app already knows what's in the kitchen and what is planned, so shopping and cooking need little extra effort.

**Job to Be Done**
When I'm planning meals or shopping, I want the app to already know what's in my kitchen and what I plan to cook, so I can waste less food and spend less effort on groceries.

**Non-Users**
The general public and commercial users. No support, billing or growth work is planned for them.

---

## Solution Detail

### Core Capabilities (MoSCoW)

Priorities below are proposals except where marked as stated by the requester.

| Priority | Capability | Rationale |
|----------|------------|-----------|
| Must | Households with private, shared data and sign-in | Several households, each private (stated) |
| Must | Ingredient and recipe catalog | Stated in scope by the requester; the base for matching everything else |
| Must | French and English interface and catalog names | Stated in scope by the requester |
| Must | Inventory with quantities, units and manual expiry dates | Stated: expiration management with manual input |
| Must | Recipes and a weekly meal plan, including meal prep sessions | Stated: manage recipes and plan meals |
| Must | Grocery list generated from the plan minus inventory | Stated: groceries consider planned meals and inventory |
| Must | Buying list items adds them to inventory; cooking a planned meal subtracts from it | The integration is the core idea (stated) |
| Should | Recipe import from a URL | Reduces data entry, a known reason apps fail |
| Should | "Use what expires soon" recipe and plan suggestions | Stated: inventory is used to optimise meal prep |
| Should | Discard logging | Needed to measure food waste |
| Could | Barcode scanning for adding items | Reduces entry effort; free lookup exists |
| Could | Offline use of lists | Useful in stores |
| Won't | Nutrition tracking | Out of scope (stated) |
| Won't | Store price comparison | Out of scope (stated) |
| Won't | Recipe sharing between households | Deferred; privacy first |

### MVP Scope

Proposed: one household can sign in, build a small ingredient and recipe catalog in French or English, record inventory with expiry dates, plan a week of meals, get a grocery list of what is missing, tick items off to add them to inventory, and mark a meal cooked to subtract what it used. That is the smallest loop that tests the hypothesis. Several households and the suggestion features follow once the loop works for one.

### User Flow

1. Add ingredients and recipes (or import a recipe from a URL).
2. Add what's in the kitchen, with expiry dates.
3. Plan the week, including a meal prep session.
4. Open the grocery list: everything the plan needs that inventory doesn't cover.
5. Shop and tick items off; they join inventory.
6. Cook; the used amounts leave inventory.
7. Items near expiry are surfaced when planning the next week.

---

## Technical Approach

**Feasibility**: HIGH

**Architecture Notes**
- Web app installable on phones (progressive web app), with no app-store publishing.
- Managed database and sign-in on a free tier; each household's data separated with row-level security. Needs a spike to confirm (see open questions).
- Quantities stored as a number plus a unit, with a "no exact amount" case, so planned meals, purchases and stock can be compared.
- Ingredient catalog with names in French and English, so matching works across the two languages.
- Recipe import from a URL using an open-source recipe parsing library that reads the structured recipe data many sites publish.
- Optional later: free barcode lookup (Open Food Facts), which needs attribution and a custom User-Agent.

**Technical Risks**

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Free project pauses after about a week without database activity | M | Scheduled keep-alive request, or accept a manual restart; revisit hosting if friends are affected |
| Units and quantity matching produce wrong stock | H | Design spike on units before the schema; allow "no exact amount"; let users correct stock |
| Inventory drifts because manual entry is too much work | H | Make buying and cooking update stock automatically; measure hand edits |
| Row-level security per household is hard to get right | M | Spike early; test that one household cannot read another's data |
| Free tier limits or terms change | L | Keep the data model portable (standard database) |
| French/English catalog duplicates and mismatched names | M | One catalog entry with names in both languages; define how user-added entries translate |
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
| 1 | Foundation | Project setup, sign-in, households with private data, French/English, catalog and units design | pending | - | - | - |
| 2 | Inventory | Stock with quantities, units and expiry dates, manual add and edit, discard logging | pending | with 3 | 1 | - |
| 3 | Recipes | Recipe catalog, manual entry, ingredients linked to the catalog | pending | with 2 | 1 | - |
| 4 | Meal plan | Weekly plan including meal prep sessions, cook action that subtracts stock | pending | - | 2, 3 | - |
| 5 | Grocery list | List generated from plan minus inventory, buying adds to inventory | pending | - | 4 | - |
| 6 | Smart suggestions | Use-what-expires-soon suggestions for recipes and planning | pending | with 7 | 5 | - |
| 7 | Import and polish | Recipe import from a URL, offline lists, optional barcode scanning | pending | with 6 | 5 | - |

### Phase Details

**Phase 1: Foundation**
- **Goal**: A working base where a household can sign in and see only its own data, in French or English.
- **Scope**: App skeleton, sign-in, household creation and joining, row-level security, interface translations, catalog structure and the units design.
- **Success signal**: Two test households cannot see each other's data; the interface switches between French and English.

**Phase 2: Inventory**
- **Goal**: A household can record what it has and when it expires.
- **Scope**: Add, edit and remove stock with quantity, unit and expiry date; discard logging; a view sorted by expiry.
- **Success signal**: Stock can be entered and corrected quickly, and expiring items stand out.

**Phase 3: Recipes**
- **Goal**: A household can keep a recipe catalog tied to the ingredient catalog.
- **Scope**: Create and edit recipes with ingredients (quantity, unit), steps and servings.
- **Success signal**: A recipe's ingredients match catalog entries, in either language.

**Phase 4: Meal plan**
- **Goal**: A household can plan a week and see whether inventory covers it.
- **Scope**: Weekly calendar, meal prep sessions, a cook action that subtracts used amounts, shortfall shown per meal.
- **Success signal**: Marking a meal cooked updates inventory correctly.

**Phase 5: Grocery list**
- **Goal**: The grocery list reflects the plan and the inventory.
- **Scope**: Generate the list from planned meals minus stock, merge duplicates, tick items to add them to inventory with an expiry date.
- **Success signal**: A full loop of plan, shop and cook leaves inventory matching what really happened.

**Phase 6: Smart suggestions**
- **Goal**: Inventory drives what to cook.
- **Scope**: Suggest recipes that use items near expiry; flag plan changes that would avoid waste.
- **Success signal**: Suggestions appear for items expiring soon and are judged useful by the friends.

**Phase 7: Import and polish**
- **Goal**: Cut data entry effort.
- **Scope**: Import a recipe from a URL, offline lists, optional barcode scanning.
- **Success signal**: A typical recipe imports with few manual edits.

### Parallelism Notes

Phases 2 and 3 can run together once the foundation exists: inventory and recipes share only the catalog. Phases 6 and 7 can run together after the grocery list, since suggestions and import don't depend on each other.

---

## Decisions Log

| Decision | Choice | Alternatives | Rationale |
|----------|--------|--------------|-----------|
| Build or adopt | Build | Self-host Mealie, Tandoor or KitchenOwl | Requester wants one integrated app and no hosting chores; none of those track inventory in depth |
| Audience | Requester and friends | Public product | Small trusted group; no billing or growth work |
| Platform | Phone-friendly web app (assumed) | Native apps | No store publishing; accepted by omission |
| Hosting | Managed free tier (assumed) | Self-hosted server | Fewer chores; accepted by omission |
| Household privacy | Private per household (assumed) | Shared recipe pool | Simpler and safer for v1 |
| Expiry dates | Kept, entered manually | Automatic only | Stated by the requester |
| Languages | French and English | English only | Stated by the requester |
| Catalog | Ingredient and recipe catalog included | Free-text items only | Stated by the requester; needed to match across inventory, recipes and lists |
| Nutrition tracking | Out | In | Stated by the requester |
| Store price comparison | Out | In | Stated by the requester |

---

## Research Summary

**Market Context**
Self-hosted tools (Mealie, Tandoor, KitchenOwl) are free and cover recipes, plans and lists, with Mealie building lists from plans. Apps with pantry tracking (Cooklist, PantrySmart, Cartplate, KitchenPal) exist, but sharing or planning sits behind paid tiers. No app found plans meals across several households around what is about to expire, though that comes from limited searching. Inventory apps are reportedly abandoned when upkeep outweighs benefit or expiry data is wrong; the evidence is anecdotal.

**Technical Context**
The repository contains no application code, only ECC configuration. A managed free-tier database with sign-in is feasible (about 2 projects and 500 MB, pausing after about a week of inactivity, per third-party summaries to verify). Open-source recipe parsers can import from structured recipe data. Open Food Facts offers free barcode lookup at about 100 reads a minute with a custom User-Agent and data attribution.

---

*Generated: 2026-11-29*
*Status: DRAFT - needs validation*
