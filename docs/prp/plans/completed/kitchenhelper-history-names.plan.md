# Plan: Translate ingredient names in the stock history

## Summary
The History page shows each event's `item_name`, a text copied when the event was written, in the language of whoever acted at that moment. A French reader therefore sees English names (and the reverse), and nothing can fix them later. Fix: events keep a link to the catalog ingredient and the page resolves the name in the reader's language when it renders; the copied text stays only as a fallback.

## Root cause (verified in the code)
- `inventory/services.py:52 log_event(... item_name=...)` stores `current.display_name` / `name` as plain text (call sites: `services.py` x3, `removal.py` x5, `consume.py` x3).
- `StockItem.display_name` -> `Ingredient.display_name` -> `name_for(translation.get_language())`, so the snapshot uses the acting user's language, or the default language for cook/shopping flows.
- `history.html` prints `row.event.item_name`; kind (`get_kind_display`), reason and levels are already translated at render time. Only the name is frozen.
- `StockEvent.item` is `SET_NULL`, so for lines that were used up or thrown away there is nothing to follow back to the ingredient: the link must be stored on the event itself.

## User Story
As a French-speaking household member, I want the history to show ingredient names in my language, so that I can read it like the rest of the app.

## Problem -> Solution
English (or mixed) ingredient names in the French history -> every catalog ingredient is shown in the language of the reader, old events included where they can be matched safely.

## Metadata
- **Complexity**: Small to medium (about 9 files, 1 schema + 1 data migration)
- **Source PRD**: N/A (bug fix, follow-up to Phase 2)
- **Estimated Files**: 9

## UX Design
Before: `Used · Wheat flour   200 g` for a French reader. After: `Utilisé · Farine de blé   200 g`.
Interaction changes: none besides the text. Dishes, custom ingredients and household-typed names are the household's own text and are not translated (by design).

## Decisions
- D1: add `StockEvent.ingredient` (FK to `catalog.Ingredient`, null, `on_delete=SET_NULL`, `related_name="+"`). `item_name` stays (fallback for dishes, custom ingredients, deleted catalog entries, and for the admin).
- D2: `StockEvent.display_name` property: the ingredient's name in the current language when linked, else `item_name`. The template and any text use it; `item_name` is no longer printed directly.
- D3: `log_event` gets `ingredient: Ingredient | None = None`; when omitted and `item` is given it uses `item.ingredient`. Every call site that logs for a catalog ingredient passes `current.ingredient` (needed when `item=None` because the line was deleted).
- D4: backfill existing events in a data migration, conservatively: (a) if `item` is still set and has an ingredient, use it; (b) else if the event is not a dish (`unit != "portion"`) and `item_name` equals (case-insensitive) exactly one catalog ingredient's English or French name, and the household has no custom ingredient with that name, link it; otherwise leave it. Reverse migration is a no-op.
- D5: no change to what is stored for dishes or the prepared-dish event (recipe name snapshot in the cook's language is out of scope, noted below).

## Mandatory Reading
| Priority | File | Why |
|---|---|---|
| P0 | `inventory/services.py:52-78,170-290`, `inventory/removal.py:30-175`, `inventory/consume.py:80-170` | every `log_event` call |
| P0 | `inventory/models.py:150-205` (`display_name`, `StockEvent`), `inventory/queries.py:68-101`, `inventory/templates/inventory/history.html` | model, query, template |
| P1 | `catalog/models.py:84-93` (`name_for`, `display_name`) | language resolution |
| P1 | `inventory/migrations/0004_stockevent_history_index.py`, any `RunPython` pattern (none yet: write a small one with `apps.get_model`) | migrations |
| P2 | `tests/inventory/test_queries.py`, `test_services_use.py`, `tests/core/test_translations.py` | test patterns |

## Files to Change
| File | Action | Justification |
|---|---|---|
| `inventory/models.py` | UPDATE | `ingredient` FK, `display_name` property |
| `inventory/migrations/0005_stockevent_ingredient.py` | CREATE | schema |
| `inventory/migrations/0006_backfill_event_ingredient.py` | CREATE | data backfill (D4), depends on 0005 |
| `inventory/services.py`, `inventory/removal.py`, `inventory/consume.py` | UPDATE | pass the ingredient (D3) |
| `inventory/queries.py` | UPDATE | `select_related("actor", "ingredient")` |
| `inventory/templates/inventory/history.html` | UPDATE | print `row.event.display_name` |
| `inventory/admin.py` | UPDATE (optional) | show ingredient in list |
| `tests/inventory/test_history_names.py` | CREATE | tests below |
| `docs/development.md` | UPDATE | one line in Inventory: events keep the ingredient so names follow the reader's language |

## NOT Building
- No translation of dish names, custom ingredient names or user-typed text.
- No change to the recipe-name snapshot on prepared-dish events (a dish keeps the name it was cooked under).
- No rewrite of `item_name` on old rows; no new language handling beyond `name_for`.

## Step-by-Step Tasks
### Task 1: Failing tests first
- **ACTION**: create `tests/inventory/test_history_names.py` (markers `integration`, `django_db`). Cases: (1) add and use flour as a user whose language is English, read `history_rows` / GET the history page with the French cookie (`settings.LANGUAGE_COOKIE_NAME`): shows "Farine de blé", and with English shows "Wheat flour"; (2) the line was used up completely (item deleted, `event.item is None`) still translates; (3) thrown-away line (`discard_stock`) translates; (4) consumed by cooking (`consume_ingredient`) translates; (5) custom ingredient and dish names appear exactly as typed in both languages; (6) a catalog ingredient renamed later shows the new name (proves it is not a snapshot); (7) event whose ingredient was deleted falls back to `item_name`.
- **MIRROR**: `tests/inventory/test_services_use.py` fixtures (`ana`, `household`, `flour`); French cookie pattern from `tests/groceries/test_shop_views.py`.
- **VALIDATE**: they fail now.

### Task 2: Model, migration, `log_event`
- **ACTION**: add field + property (D1, D2); `makemigrations`; extend `log_event` (D3) and pass `ingredient` at all 11 call sites (`current.ingredient`, `ingredient` in `consume`, `item.ingredient` in add/edit).
- **GOTCHA**: `StockItem.ingredient` can be None for custom ingredients and dishes; pass None then. Do not import `catalog` models at module level in a way that creates a cycle (inventory already imports catalog).
- **VALIDATE**: `uv run pytest tests/inventory -q`.

### Task 3: Backfill migration
- **ACTION**: `RunPython(forward, noop)` in `0006`, implementing D4 with `apps.get_model` and iterating in batches (`.iterator(chunk_size=500)`, `bulk_update`); build an `{casefolded name: ingredient id}` map from `name_en` and `name_fr`, dropping names that map to two ingredients; load each household's custom names once per household.
- **TESTS**: call the forward function directly with real model classes (pattern: import the function from the migration module via `importlib`): linked by `item` when present; linked by unique name; not linked when ambiguous, when a custom ingredient has that name, or when `unit == "portion"`; idempotent (second run changes nothing).
- **GOTCHA**: SQLite and PostgreSQL both fine; keep it one transaction (default `atomic`).

### Task 4: Page and query
- **ACTION**: `recent_events` adds `select_related("ingredient")`; template uses `display_name`; assert the history page's query count stays constant (add to the new test with `django_assert_max_num_queries`).

### Task 5: Docs, checks, review
- **ACTION**: docs line; `./scripts/checks.sh`; `uv run pytest -m e2e -q`; run `django-reviewer` on the diff; commit; report. No French strings to add (no new text).

## Testing Strategy
| Test | Input | Expected |
|---|---|---|
| French reader, English actor | event logged under English | French name |
| Used up line (`item` None) | full consumption | French name via the event's ingredient |
| Custom / dish | typed names | unchanged |
| Renamed catalog entry | edit `name_fr` | history follows |
| Ingredient deleted | FK null | `item_name` fallback |
| Backfill | ambiguous / custom clash / portion | left alone; others linked |
| Query count | 50 events | constant |

## Validation Commands
```bash
export KH_SECRET_KEY=checks-only-placeholder-key-0123456789-abcdefghijklmnopqrstuvwxyz KH_ALLOWED_HOSTS=localhost KH_DATA_DIR=/tmp/kitchenhelper-checks-data
uv run python manage.py makemigrations --check --dry-run
./scripts/checks.sh
uv run pytest -m e2e -q
```
EXPECT: no pending migrations, all green, coverage at least 80%.

## Acceptance Criteria
- [ ] The French history shows French ingredient names, the English one English names, for new and (matchable) old events
- [ ] Used-up and thrown-away lines translate too
- [ ] Custom ingredient and dish names unchanged
- [ ] Backfill is safe to run twice and never links an ambiguous name
- [ ] ruff, mypy, bandit clean; tests green

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Backfill links a custom ingredient to a catalog one | Low | Wrong name on an old row | D4 refuses when the household has a custom item with that name |
| Old events stay in the logged language when no safe match | Medium | Some old rows untranslated | Accepted, listed in the report |
| New field forgotten at a future `log_event` call | Medium | Regression to English names | Default derives from `item.ingredient`; test per flow (add, use, discard, cook) |

## Notes
- Related but out of scope: prepared-dish names (`recipe.name_for(get_language())` at cook time, `plans/cooking.py:322`) are also frozen at the cook's language; if that shows up as a complaint, the dish line already has `source_recipe` and the same read-time approach applies.
- I could not check which rows in your preview look untranslated; the cause above comes from the code. If a French name is still wrong after this, send me the ingredient and I will check its `name_fr` in the catalog.
