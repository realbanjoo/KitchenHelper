# Plan: Catalog curation (Phase 8)

## Summary
Admins get a curation area for what households created themselves: custom foods, custom
recipes and custom tools. They can fix names, **promote** an item into the shared catalog, or
**merge** several households' custom copies into one catalog item. When the unit changes, the
admin sets the conversion and every household's stock, recipe lines and plan items follow. Every
change is previewed first, runs in one transaction and is recorded.

## User Story
As an admin, I want to turn what households add into catalog entries with both names and the right
unit, so that the catalog grows from real use and nobody loses their quantities.

## Problem → Solution
Custom items live inside one household forever, duplicated across households, with one name and
no review. → One admin place to review, fix, promote or merge them, keeping every household's data.

## Metadata
- **Complexity**: Large (about 22 files, one small model)
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 8 "Catalog curation"
- **Success signal (PRD)**: a custom item merged into the catalog keeps the household's quantities (converted by the admin's rule if the unit changed) and appears with both names.

---

## UX Design
### Before
```
Django admin: Foods list shows only catalog foods (household foods hidden). No way to see, fix or
share custom foods, recipes or tools.
```
### After
```
Admin > Curation
  [Foods] [Recipes] [Tools]            "37 custom foods, 9 names used by several households"
  Cheese (hard) .... 3 households, 12 stock lines, 4 recipe lines   [Promote] [Merge into...]
  Sourdough starter  1 household                                    [Promote] [Edit name]
Promote form:  key (suggested)  English name  French name  aisle  unit  defaults
               "Unit changes g -> kg: 1 g = [0.001] kg"   (required only if the unit changes)
Preview: "Will convert 12 stock lines, 4 recipe lines, 1 plan item in 3 households. 0 problems."
  [Confirm]   -> "Done. Export the catalog files to keep the repository in step."  [Export]
```
### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Custom food | private forever | promoted or merged by an admin | household keeps stock, recipes, history |
| Custom recipe | private forever | promoted when every part is in the catalog | else the page lists what to merge first |
| Custom tool | name only | becomes a catalog tool; owners and recipe lines re-linked | |

---

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `catalog/models.py` (`Food`, `Tool`, constraints `food_catalog_or_household_shape`, `household_food_has_no_key`) | A promoted food must satisfy the catalog shape: key, both names, no household |
| P0 | `catalog/admin.py` (`_require_admin`, `CatalogAdmin`, export/import views, `FoodAdmin.get_queryset`) | Admin patterns, how catalog admin pages are protected, CSV export to reuse |
| P0 | `inventory/models.py` (`StockItem.food` RESTRICT, `StockEvent.food` SET_NULL plus name/unit snapshot, `OwnedTool`) | Everything that points at a food or a tool |
| P0 | `recipes/models.py` (`Recipe`, `RecipeIngredient` unique constraints, `RecipeTool`, `output_food`/`output_amount`) | Recipe shape rules, what must be in the catalog first |
| P0 | `plans/models.py` (`PlanEntry.food`, `quantity`) | Buy items carry a food and an amount in its unit |
| P1 | `catalog/measures.py` (`MeasureType`, `UNIT_FOR`, level rules) | Which unit changes are convertible; level cannot convert to an amount |
| P1 | `catalog/services.py`, `catalog/seeding.py` | Seeding never overwrites; keys are unique |
| P1 | `core/i18n.py` (`normalize`), `recipes/seeding.py` | Name matching; recipe validity rules a promoted recipe must also meet |
| P2 | `docs/operations.md` (catalog repository section) | Export and commit flow |

## Patterns to Mirror
- Rules in a `services.py`-style module, keyword-only, `check_access` first (here: the actor must be an admin), `@transaction.atomic`, `select_for_update` on the rows being moved.
- Read models in `queries.py`; views thin; admin pages under `catalog/admin.py` with `_require_admin`.
- Errors are `DomainError` subclasses shown as form errors (see `groceries/errors.py`).
- Tests first: `tests/catalog/`, builders in `tests/conftest.py` (`flour`, `household`, `ana`) and `tests/helpers.py`.

---

## Design
### Foods
- **List** (`catalog/curation_queries.py`): custom foods grouped by normalized name (`normalize`) across households, with usage counts (stock lines, recipe lines, plan items, history events) and households count. Filters: unreviewed, same name in several households.
- **Edit name** (typo fix): changes the household's own food; unique per household stays enforced.
- **Promote** (`promote_food`): the same row becomes a catalog food: `household=None`, `key` (unique, validated, suggested from the English name), `name_en`, `name_fr` (both required), aisle, defaults. Stock lines, recipe lines, plan items and events keep their food id, so nothing moves. Other households' same-name custom foods are *not* touched (offer **Merge** for them).
- **Merge** (`merge_foods`): sources `S1..Sn` (custom foods of any household) into a target catalog food `T` (existing). For each source a **factor** (default 1 when measure and unit match; required otherwise). Repoint and convert: `StockItem.amount`, `StockEvent.amount` (food id and snapshot name kept), `RecipeIngredient.quantity`, `PlanEntry.quantity`, and `Recipe.output_amount` when the source is a recipe's output; then delete the source. If a recipe ends with two lines for `T`, sum them (unique constraint). Stock lines stay separate lines.
- **Unit change on promote or merge**: allowed between amount types (weight/volume/count/portions) with an explicit factor ("1 source unit = f target units"); level to amount or back is refused (a level has no quantity to convert). Amounts are quantized to the column precision; rows that would round to zero are reported in the preview.
### Recipes
- **Promote** (`promote_recipe`) only if every ingredient food, the output food and every tool are catalog items (otherwise the page lists the blockers with their own Promote/Merge links). Needs key, English and French names. The same row becomes a catalog recipe (`household=None`), so plan items that use it keep working; the recipe's author household keeps it as a catalog recipe. Name clash with an existing catalog key is refused.
### Tools
- **Promote custom tool** (`promote_tool`): create or pick a catalog `Tool` (key, both names) and re-link `OwnedTool.custom_name` and `RecipeTool.custom_name` rows of every household that used that name (case-insensitive): set `tool`, clear `custom_name`; where a household already owns the catalog tool, drop the duplicate.
### Safety, preview and record
- Every operation has a `preview_*` that returns counts and problems without writing; the confirm step re-runs the operation in one transaction and refuses if the preview no longer holds (rows changed meanwhile).
- New small model `CatalogChange(admin FK SET_NULL, kind, source text, target text, factor Decimal null, counts JSON, created_at)` for traceability (conversions cannot be undone, so the record says what was done).
- After a change the admin sees a pointer to the existing catalog export (Foods, Recipes, Tools CSV) so the catalog repository can be updated; the DB stays the source of truth until exported.

---

## Files to Change
| File | Action | Justification |
|---|---|---|
| `catalog/curation.py` | CREATE | Services: `promote_food`, `merge_foods`, `promote_recipe`, `promote_tool`, previews, `CurationError` |
| `catalog/curation_queries.py` | CREATE | Grouped lists and usage counts |
| `catalog/models.py`, `catalog/migrations/00NN_catalogchange.py` | UPDATE/CREATE | `CatalogChange` |
| `catalog/curation_forms.py` | CREATE | Promote/merge forms (key, names, unit, factor) |
| `catalog/curation_views.py`, `catalog/urls.py` (admin URLs wired in `catalog/admin.py`) | CREATE/UPDATE | Admin-only pages |
| `catalog/templates/admin/catalog/curation_*.html` | CREATE | List, promote, merge, preview, done pages (follow `docs/design-direction.md`) |
| `core/templates/admin/base_site.html` | UPDATE | Link "Curation" |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | Strings |
| `docs/operations.md`, `docs/development.md`, PRD | UPDATE | Guide: review, promote, merge, export, commit |
| Tests | CREATE | see below |

## NOT Building
- Automatic duplicate detection beyond same normalized name; no fuzzy matching or suggestions.
- Undo of a merge (the record shows what happened; restore from backup).
- Edit of a household's data other than the repointing described.
- Importing from an external provider (a later change can feed the same promote path).
- Offline use of curation (admin tools need a connection).

---

## Step-by-Step Tasks
1. **Tests first**: `tests/catalog/test_curation.py` (services), `test_curation_views.py` (admin only: staff or app admin, 404/403 for members), `tests/migrations` none.
2. **Queries**: grouped custom foods, usage counts in a fixed number of queries.
3. **Promote food** + preview; guards: missing key/names, key clash, measure type rules; stock/recipes/events/plan keep ids; unit change with factor converts every amount (and rejects level to amount).
4. **Merge foods**: repoint, convert, sum duplicate recipe lines, handle source being a recipe output, delete sources; refuse when target is not a catalog food or source is catalog.
5. **Promote recipe**: blockers list, then promote; **promote tool**: re-link owners and recipe lines.
6. **Record**: `CatalogChange` rows.
7. **Views/templates**: list tabs, forms, preview and confirm, done page with the export pointer; admin only.
8. **E2E**: admin promotes a custom food used by two households (one with a unit change) and sees both names in a recipe and the stock with converted amounts.
9. **Docs/PRD/French**.
- **GOTCHAs**: update FK rows *before* deleting the source (RESTRICT); lock affected stock lines and recipes with `select_for_update` in one order (food, recipes, stock, plan); quantize with the same `Decimal` precision as the columns; a custom food's `key` is NULL (constraint `household_food_has_no_key`), so set household and key in one save; PostgreSQL: do not alter tables in the same transaction as these updates (this plan adds one new table in its own migration).

## Testing Strategy
| Test | Expected |
|---|---|
| Promote keeps stock, recipe lines, plan items, events (same ids, same amounts) | yes |
| Promote with g to kg and factor 0.001 | every amount scaled once, history included |
| Level to amount, missing factor, zero or negative factor | refused |
| Merge two households' "cheese" into a catalog food | both households' data now point at the catalog food; sources deleted |
| Recipe with both source and target lines | lines summed, unique constraint holds |
| Promote recipe with a custom ingredient | refused, blockers listed |
| Promote tool | owners and recipe lines re-linked, duplicates removed |
| Non-admin | refused |
| Preview then data changes then confirm | refused with a clear message |
| Failure halfway | nothing changed (atomic) |

### Edge cases
- [ ] Source food in a household's plan (buy items) and history only
- [ ] Same-name foods differing in unit across households
- [ ] Very small amounts rounding to zero
- [ ] Key already used, key with bad characters
- [ ] A queued offline change still referencing a deleted source food id (replay reports "no longer exists")

## Validation Commands
```bash
export KH_SECRET_KEY="checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz" KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kh
./scripts/checks.sh && uv run pytest -m e2e -q
```
EXPECT: green. Manual: browser checks at 390/320/768/1280 px, light and dark, `accessibility` and `click-path-audit`.

## Acceptance Criteria
- [ ] An admin can review custom foods, recipes and tools and see who uses them
- [ ] Promote and merge keep every household's quantities, converted by the admin's factor
- [ ] A custom recipe is promoted only when all its parts are in the catalog
- [ ] Every change is previewed, atomic and recorded; the admin is pointed to the catalog export
- [ ] Tests first, checks pass, French complete

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A wrong factor corrupts many households' amounts | Medium | High | Preview with example numbers, confirmation, `CatalogChange` record, backups |
| Long transaction locks the database | Low | Medium | Small data; one household at a time inside the transaction is not needed at friends scale |
| Catalog repo and DB drift | Medium | Medium | Done page points to the export; documented flow |
| Unique constraint collisions in recipes and tools | Medium | Medium | Explicit merge rules and tests |

## Notes
- `merge_foods` is the shared core: the admin calls it for any custom foods across households; members call a household-limited wrapper `merge_own_food` for their own custom foods (Phase 9, "Did you mean ...?" review), so most merges need no admin. Admins mainly promote what no household can match.
- The catalog form gets the `essential` flag (foods the phone always saves).
- This is where household custom foods created offline (see the full-offline plan) end up: they are ordinary custom foods once sent.
- An external catalog provider later feeds the same `promote_food` path (a provider item is promoted on first use).
