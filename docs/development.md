# Development guide

This is the short guide every contributor and coding agent reads first. When a pattern changes, update this file in the same commit.

## Commands

| Task | Command |
|------|---------|
| Install dependencies | `uv sync` |
| Run all checks (same as CI) | `./scripts/checks.sh` |
| Run the tests | `uv run pytest -m "not e2e"` |
| Browser test | `uv run pytest -m e2e` |
| Lint and format | `uv run ruff check .` and `uv run ruff format .` |
| Type check | `uv run mypy .` (needs the `KH_*` placeholders that `scripts/checks.sh` sets) |
| Run the dev server | `KH_SECRET_KEY=$(python3 -c "print('d'*60)") KH_ALLOWED_HOSTS=localhost KH_DEBUG=true uv run python manage.py runserver` |
| New migration | `uv run python manage.py makemigrations` (commit the file) |
| Update French text | `uv run python manage.py makemessages -l fr --no-location --no-obsolete --ignore=.venv --ignore=.claude --ignore=.factory --ignore=staticfiles --ignore=tests`, fill in the empty `msgstr` entries in `locale/fr/LC_MESSAGES/django.po`, then `uv run python manage.py compilemessages` |

Translations need GNU gettext (`apt-get install gettext`). `ruff format` and ruff's `I` rules replace black and isort: same output, one tool.

## Layout

Flat Django apps at the repository root:

- `core`: shell templates, health check, manifest, shared errors and helpers.
- `accounts`: users, sign-in, password rules, admin seeding.
- `households`: households, membership, moderators, invitations.
- `catalog`: foods (the shared catalog and each household's own), tools, quantity model, CSV import and export, seeding.
- `inventory`: household stock, expiry, history and the tool list.
- `recipes`: catalog and household recipes, scaling, copying and the recipe form.
- `plans`: what a household intends to cook (one running plan), what it lacks, and cooking.
- `backups`: database backup and restore.
- `kitchenhelper`: project settings and URLs.
- `tests/<app>/`: tests mirror the apps.

## Where code goes

- **Business rules** live in `services.py` as plain functions with keyword-only arguments and an explicit `actor`. They run inside `transaction.atomic`, raise a `DomainError` subclass when a rule is broken, and return the new state.
- **Views** parse the request, call one service, translate a `DomainError` into `messages.error(...)`, and render or redirect. No rules in views.
- **Value objects** (quantities, parse results, reports) are `@dataclass(frozen=True)`. Never mutate shared objects; build a new one.
- **Configuration** is read through `kitchenhelper/env.py`. A missing required value raises `ImproperlyConfigured` naming the variable, never its value.

```python
@transaction.atomic
def demote_moderator(*, actor: User, household: Household, target: User) -> Membership:
    require_moderator_or_admin(actor, household)
    ...
```

## Household access

Every page that belongs to a household uses `HouseholdMemberRequiredMixin` (in `households/mixins.py`). It reads `<uuid:household_id>` from the URL, answers 404 when the user is not a member and not an admin, and sets `self.household` and `self.membership`. Never look a household up by id inside a view without it. Admins can see and do everything.

### Adding a household page

1. Put the rule in `households/services.py` (or the app's `services.py`), with a test first.
2. Write a class-based view that inherits `HouseholdMemberRequiredMixin` first, then a Django view
   class; it gets `self.household`, `self.membership` and `self.can_moderate`.
3. Add the URL under `h/<uuid:household_id>/...` and the template in `<app>/templates/<app>/`.
4. Test that a member of another household gets a 404 and that an admin can open it.

```python
class PantryView(HouseholdMemberRequiredMixin, TemplateView):
    template_name = "pantry/list.html"
```

## Food (`catalog.Food`)

- **One type for everything that is eaten, bought, kept or cooked**: flour, cooked rice, a lasagne. A `Food` is either in the shared catalog (no household, a unique `key`, both names) or a household's own (a household, no key, one name kept in `name_en`). The database enforces this with check constraints, and household food names are unique per household, ignoring case.
- **Icon**: `Food.icon` names a picture in `core/static/core/foods/` (Fluent UI Emoji 3D, MIT; slugs in `catalog.icons.ICON_SLUGS`). It is data: an optional `icon` column in the catalog CSV (older files without it still load, export always writes it) and a field in the catalog admin. Empty means "use the aisle icon" (`catalog.icons.icon_for_food`). Migration `0003` fills it for foods seeded before the column existed.
- **Measure types**: weight (g), volume (ml), count (item), portions (portion, for cooked dishes) and level (by feel). A food has exactly one, and so one unit, everywhere it is used.
- **Dishes are foods counted in portions** (cooking and leftovers, or "Add food that is not in the list" with Portions; there is no separate dish screen). `inventory.services.dish_food` finds or creates the household's food of a name; `add_dish` and `consume.add_prepared` store portions of it. There is no separate dish or custom ingredient model.
- **Catalog recipes use catalog foods only** (checked when they are loaded); household recipes can also use the household's own foods.
- **Stock, plan needs and the grocery list key a food as `f:<id>`** (`plans.coverage.stock_key`).

## Inventory (`inventory/`)

- **Stock is a set of lines (lots).** Each purchase is its own `StockItem` with its own place and expiry date. A line is some food (`StockItem.food`: catalog, or the household's own, dishes included). Amounts are in the food's unit (g, ml, item, portion); level foods hold a level instead of an amount.
- **Rules live in three modules.** `services.py` puts food in (add, edit, create a food, dishes), `removal.py` takes it out (use, move with splitting, discard), `tools.py` keeps the tool list. Every function starts with `check_access`, re-reads the line with `locked_item` (locked, and only if it is in the same household) and writes a `StockEvent`.
- **History events keep the food** (`StockEvent.food`), so the History page shows its name in the reader's language; `item_name` is only the fallback for a household food (single-language) and removed foods. Pass `food=` to `log_event` when the line is deleted.
- **Pure helpers** (no database): `defaults.py` (display, expiry state, suggestions, `is_default`) and `search.py` (accent-insensitive name search).
- **Amount lines at zero are deleted; level lines stay at "out"** (the grocery list will read that as "needs buying").
- **Pages** inherit `StockPageView` (it uses `HouseholdMemberRequiredMixin`) and every query filters by `self.household`. A line or custom item of another household is a 404.
- **Stock, Plan and Groceries are tables with a filter panel** (`core/_table_toolbar.html`, `core/_table_panel.html`, `core/static/core/lists.css`, `core/static/core/stock-table.js`). Filtering is a pure module per app (`inventory/stock_filter.py`, `plans/plan_filter.py`, `groceries/grocery_filter.py`) fed by GET parameters, so every page works without JavaScript. See section 3.5 of `docs/design-direction.md`.
- **The tab bar** (`households/_tabs.html`) is added by extending `households/household_base.html` and setting `active_tab`.

## Recipes (`recipes/`)

- **One `Recipe` model for both kinds.** A catalog recipe has `household` empty, a unique `key` and both names. A household recipe has a household, no key, and keeps its single-language text in the `_en` fields (display falls back to the other language when one is blank).
- **Lines are in each food's own unit** (g, ml, count, portions). "By feel" foods have no amount. The optional display measure (for example "3 pots") is shown beside the exact amount. Scaling by servings is display-only: `scaling.py` does the arithmetic and rounds sensibly; nothing is saved.
- **Rules live in `services.py`** (`create_recipe`, `update_recipe`, `delete_recipe`, `copy_to_household`); `queries.py` builds the read models for the pages; `forms.py` turns the four forms (header plus ingredient, step and tool rows) into one `RecipeInput`. Rows left blank are ignored; typed names are resolved in either language, without accents.
- **Catalog recipes load whole from four CSV files** (`csv_io.py`, `seeding.py`) after the foods and tools, and are never overwritten. A recipe with one bad line is rejected whole and reported. They cannot be edited in the app: a household copies one and edits the copy.
- **Every recipe makes a food** (`output_food` + `output_amount`, the amount for the stated servings, in that food's unit; scaled with `scale_amount`). Without a choice a household recipe makes a portions food named like the recipe (`inventory.services.dish_food`, amount = servings). A catalog recipe's output must be a catalog food; level and always-at-hand foods cannot be outputs. A meal prep pre-fills storing all of the output, a plain cook none (`plans.cooking.default_output`); `inventory.consume.add_prepared` stores it as stock of that food with its `source_recipe`.
- **Limits** (500 recipes per household, 80 food lines, 80 steps, 30 tools per recipe) are in `services.py`.
- **Admin:** `recipes/admin.py` lists only catalog recipes and offers no household-only fields.
- **Curation (`curation/services.py`, its own app above the household apps):** admins promote household foods, recipes and tools into the catalog or merge foods into a catalog food. Every step has a `preview_*` and a confirm that re-checks the counts; it runs in one transaction, moves foreign keys before deleting sources (RESTRICT), and records a `CatalogChange`. Level and amount foods are never converted into each other. Pages are in `curation/views.py`, wired from `curation/urls.py` at `/admin/curation/`.

## Plans (`plans/`)

- **One running plan per household, no dates, weeks or slots.** A `PlanEntry` is one planned item in the order added: cook or meal prep. Nobody plans a purchase or a meal to eat from stock (eating a stored dish is *Use* on its stock line): shopping is recorded on the grocery list, which adds stock and so shrinks every shortage. It keeps a title snapshot, so deleting its recipe never loses it. Done items move to "Recently done" (the last 10; `pruning.py` removes older ones).
- **`coverage.py` is the shortfall engine.** A running balance over the plan in the order added: each item takes from stock totals in turn, so two items cannot count the same bag. Nothing is reserved. It returns structured shortages (ingredient, missing amount) because the grocery list is built from them. Cooked things are ordinary foods and there are no links between recipes: the food a planned **meal prep** will make (`planned_outputs`, `Output`) is a future pool per food, used after stock and never by the item that makes it, whatever the plan order; `Coverage.from_plan` says what it covered (`walk` returns shortages and sources, `balance` shortages only).
- **`cooking.py` applies what the cook agreed to, in one transaction.** `cook_suggestion` pre-fills the form (recipe scaled to the portions cooked, what stock holds, prepared portions to store); `cook_entry` takes ingredients earliest-expiring first (`inventory.consume`), steps a level ingredient down only if ticked, uses other stock lines, stores prepared portions with their recipe, and finishes the item. **Short stock never blocks**: it takes what exists and reports the rest.
- **Rules live in `services.py`** (add, change, remove); views stay thin (`views.py`, `cook_views.py`); forms are in `forms.py` and `cook_forms.py`.
- **Prepared dishes** are dish lines with a nullable `source_recipe` (kept when a line is split). `inventory` never imports `recipes` at runtime.
- **Limits:** 60 planned items per household, portions 1 to 100, at most 3 stored rows and 10 extra stock lines per cooking.

## Groceries (`groceries/`)

- **The list is not stored.** `queries.grocery_list` derives it on every request from the plan (`plans.coverage`) and the stock: To buy (shortages merged across items), Running out (level lots at "out"), and Tools (required, missing). Hand-written items are separate (see below) and are not part of it. Its `signature` captures what the review page was built from.
- **Aisles:** `Food.aisle` (`catalog.models.Aisle`, in shopping-walk order). The `aisle` column of `foods.csv` is required.
- **`suggestions.py`** proposes what to buy: the smallest pack multiple that covers the shortage, else the shortage rounded up; level items go back to "full".
- **`services.record_shopping` is the only writer.** The list page is the checklist form: every row is editable on the spot (amount; place and expiry in a `<details>` whose summary shows the defaults), rows start unticked, "Tick all" is a small enhancement in `ui.js`, and "Add ticked items to stock" applies only the ticked rows in one transaction. `groceries:shop` just redirects to the list. The list groups by aisle (default) or by recipe (`?group=`, remembered in the session; `queries.by_aisle` / `by_recipe`): an ingredient needed by several recipes is one row, under the first. It recomputes the list and raises `StaleListError` if a line is no longer on it, and the view also rejects a changed signature. Form field names come from line identity (`buy_f_<food pk>`, `buy_t_<tool>`), never from position, so they do not depend on the language.
- **Manual items** (`models.ManualGroceryItem`, rules in `manual.py`): free-text name, optional quantity and unit, a "got it" tick and remove (one or all ticked). They are stored, belong to the household, never touch stock or the signature, and show in a "Your own items" section outside the shopping form (own POST forms: `manual_add`, `manual_toggle`, `manual_remove`, `manual_clear`). Limit 100 per household.
- **Navigation:** the bar is Stock, Plan, Groceries, More. "More" holds Recipes, Tools and Members (`households/more.html`); recipe pages light up the More tab.
- Matching planned cooked output against needs is Phase 6.

## Suggestions (`suggestions/`)

- **Queries only, read-only**: `suggestions.queries.use_soon(household, only=None)` returns what expires within `EXPIRING_SOON_DAYS` (3), whether the plan uses it, up to 5 recipe ideas and expiring prepared dishes, or None when there is nothing to say. A fixed number of queries. It never adds or changes anything: the "Add to the plan" links open the existing add form pre-filled (`?kind=cook&recipe=<id>`).
- **Used by the plan** means the planned cook and prep items need at least what the expiring lines hold (`plans.coverage.plan_needs`, built on the same `needs_of` as the shortfall engine); less is "partly" (the leftover is shown), none is "unused".
- **Ideas** are the catalog's and the household's own recipes not already planned, ranked by how many expiring ingredients they use, then how many ingredients stock lacks, then name.
- **Where it shows**: the Plan page and the Stock page share `suggestions/_use_soon.html`. On Stock, a line expiring soon has "Cook with this" (`?use=<ingredient key>`, validated against the expiring keys) that limits the card to that ingredient. `inventory` imports `suggestions` inside the view method so it never depends on recipes or plans at import time.

## Stylesheets

- `core/static/core/app.css`: the tokens and everything shared (header, forms, buttons, cards, tabs, recipes).
- `core/static/core/lists.css`: the list pages (Stock, Plan, Groceries) and "Use soon". It loads after `app.css` and uses its tokens; do not define colours in it.
- Each stays under 800 lines (`tests/core/test_frontend.py`). A new file is linked in `core/base.html` and added to `STYLESHEETS` in that test.

## Themes

Colours are tokens in `core/static/core/app.css`. The dark set exists twice (phone setting and menu choice); edit both, a test compares them. How the choice is stored and applied: `docs/design-direction.md`, section 3.2b.

## Food icons (`catalog/icons.py`)

- A food's picture is data on the food: the `icon` column of `starter-catalog/foods.csv` (`Food.icon`, validated against `ICON_SLUGS`), so French and English show the same icon. The column is optional in a file (older files without it still load) and always exported. A food without an icon (a household food, or a catalog food with no good match) shows its **aisle** icon; a free-text grocery item is matched by name (either language, simple plurals) and falls back to a **basket**.
- Pictures are Microsoft Fluent UI Emoji 3D (MIT; licence beside them), 96 px WebP in `core/static/core/foods/<slug>.webp`. To add a picture: put the file there and add its slug to `ICON_SLUGS`; to give a food an icon set its `icon` (CSV or the catalog admin). `tests/catalog/test_icons.py` fails when a file and `ICON_SLUGS` disagree or a picture is used by nothing.
- In templates: `{% load food_icons %}` then `{% food_icon food_or_slug %}`. Always decorative; the name must be printed beside it. Query dataclasses carry an `icon` slug (`LineView`, `Expiring`, grocery `Row`); stock rows use `row.item.food`.
- Icons are cached by the service worker like any static file (the first time a page showing them is opened online), so offline pages that were visited keep their icons.

## Offline (`core/static/core/sw.js`)

The service worker saves household pages (`SAVED_PAGE`: `/households/` and `/h/<id>/` stock,
recipes, plan, groceries, tools, more) except pages that create or invite (`NEVER_SAVED`) and any
page with a query other than `group`. Only plain 200 HTML answers are saved, never a redirect (so a
sign-in page is not stored under a household address). Network first, copies refreshed on every
visit, at most `MAX_PAGES`, oldest dropped first. The saved copy has no flash messages and carries
`<meta name="kh-saved">` (read by the banner). `offline-prefetch.js` fetches pages one and two taps
away (sends `X-KH-Prefetch: 1`; `PrefetchMiddleware` keeps those requests from using up flash
messages) at idle time. Ticks on the grocery list are kept in `localStorage` under the list's
signature. Signing out, or seeing any signed-out page, clears saved pages and ticks.
Bump `PAGES` or `STATIC` in `sw.js` only when the cache format changes. A new page worth keeping
offline needs its path in `SAVED_PAGE` and in `WANTED` (`offline-prefetch.js`), and a GET with no
side effects. Every named route must also be listed in `core/offline.py`; `tests/core/test_offline_routes.py`
runs both scripts against all addresses and fails when they disagree with that table (or when a
new route is missing from it). Browser tests wait for pages with `tests/e2e/saved_pages.py`; background fetching is
off in e2e unless a test turns on `settings.OFFLINE_PREFETCH`.

### Making an action work offline

A quick action (one tap or one short form, an existing item, no search or creation) can be saved
on the phone when there is no signal. To allow one: add `data-offline-queue` to its form and
`{% include "core/_offline_fields.html" with offline_label=... offline_next=... %}` inside it
(`offline_next` is the saved page to return to); for a stock action set `offline_queue = True` on
its view. The worker (`sendOrKeep` in `sw.js`) keeps a POST to `/h/<id>/...` that failed for lack
of signal and carries `kh_queue=1`; `offline-queue.js` shows it as waiting and sends it with the
`kh_request_id` the form got when it was submitted. `ProcessedRequestMiddleware` applies a request
id once: it is kept only when the request redirected, so refusals and errors can be sent again.
Replay goes through the normal view, so every rule in `services.py` still applies; a replay that
is refused, shows a warning or re-shows the form is kept as failed. `tests/core/test_offline_forms.py`
lists which pages carry the fields, so a new one is a deliberate choice.

### The saved food list and adding stock offline

`GET /h/<id>/foods.json` (`inventory.views.FoodsJsonView`, members only, ETag, `private`) holds the
household's *working set* from `recipes.working_set.working_set`: foods it has used (stock, history,
recipes it owns or planned), its own foods, and catalog foods flagged `Food.essential` (set in the
catalog admin or the required `essential` CSV column; no other food is ever added). The cap is 600;
used and own foods are never cut. The worker keeps it like a page (`FOODS_LIST` in `sw.js`) and
`offline-prefetch.js` refreshes it. `core/static/core/foods.js` searches it with the server's name
rule (no case, no accents) on the `stock/add/` page (`_add_picker.html`); the page is saved so it
opens offline. `POST stock/add/` takes `food` (an id) or `food_name` + `measure_type` (a food made
on the phone: `inventory.services.food_by_name` finds the catalog or own food first, otherwise the
view creates an own food), so one rule set serves online and offline. A form that **creates**
something carries `kh_create=1` (it must not lock its own page while waiting) and `kh_kind` (the
`offline-overlay.js` card "Not sent yet" on the list marked `data-overlay`).

Plan items and stock edits work the same way (stage E2). `SAVED_FORMS` in `sw.js` lists the
creating or editing pages that are kept anyway (`stock/add/`, `stock/<id>/edit/`, `plan/add/`
with `?kind=cook|prep`, `plan/<id>/edit/`). The queue sends to the bare path, so anything that
the address carried must also be in the body: the plan add form posts `kind` as a field.

Recipes (stage E3): the recipe form, copy, delete and the "food of your own" form are queued too.
Ingredient, tool and recipe references are **names**, so a food, a recipe using it and a plan
item made offline are sent oldest first and resolve each other. Forms that make something carry
`kh_create` (not locked while waiting) and `kh_kind` (overlay card); `data-label-from="name"`
adds what was typed to the waiting label ("New recipe: Milk rice"); `data-online-only` buttons
rest while offline (they open pages that are not saved).

Dating (stage E4): every queueable form carries `kh_occurred_at` (milliseconds, set at submit).
`ProcessedRequestMiddleware` reads it through `core.clock.parse_occurred_at` (only the last 14
days, never the future) and keeps it for the request, so `inventory.services.log_event` and
`plans.services.finish` use `core.clock.action_time()` instead of `timezone.now()`: a replayed
change is dated when it was made. Use `action_time()` for any new timestamp a queued action sets.

"Did you mean …?" (E4): `catalog.matching.suggestions(household)` proposes at most three catalog
foods for each own food (same name in either language first, then prefix, contains, shared words;
level and amount foods never match each other; `Food.match_dismissed` hides a food).
`inventory/review_views.py` (`stock/foods/review/`) turns a member's answer into
`curation.services.merge_own_food`, the Phase 8 merge core limited to the member's household, and
records it as `merge_own_food` in `CatalogChange`. Never merge without an explicit answer.

## Errors and logging

- Raise `DomainError` subclasses for rule violations; the message is safe to show a user.
- Use `logging.getLogger(__name__)`. No `print()`.
- Never log or display passwords, tokens, invitation links or reset links.
- Never swallow an exception silently.

## Tests

- Write the test first, watch it fail, then implement.
- pytest with markers `unit`, `integration`, `e2e`; Arrange, Act, Assert; descriptive names.
- Coverage must stay at 80% or more (`scripts/checks.sh` enforces it).
- External services (GitHub, SMTP) are mocked. Tests never use real secrets.

## Typing

Every function signature is annotated; avoid `Any` (ruff's ANN401 is switched off only because Django
overrides pass `*args, **kwargs` through). mypy runs in strict mode everywhere (migrations and tests excepted). Admin, form and view modules that subclass Django generics are allowed plain generic types, since those classes cannot be subscripted at runtime.

## Security

- No secrets in code, tests or logs. Placeholders in `.env.example` stay blank.
- All state changes use POST with CSRF protection.
- Validate every upload and every external response; never trust them.
- Escape spreadsheet-dangerous cells (`=`, `+`, `-`, `@`) in every export.
- Auth, input handling, uploads and external calls get a `security-reviewer` pass before commit.

## Definition of done

1. `./scripts/checks.sh` passes.
2. New behaviour has tests; French translations exist for every new string.
3. `code-reviewer` has reviewed the change (and `security-reviewer` for the areas above); CRITICAL and HIGH findings are fixed.
4. One commit per checkpoint of the plan, with a conventional message (`feat:`, `fix:`, `docs:`, ...).

## Do not

- Build SQL from strings.
- Put business rules in views or templates.
- Mutate a shared object or module-level state.
- Add a dependency without a reason that is written in the commit message.
- Skip or weaken a test to get a green run.

## Silencing warnings

A `type: ignore[code]` or `noqa: CODE` needs the specific code and a short reason on the same line. Ruff fails on a bare `type: ignore` (`PGH003`) and on a marker that no longer silences anything (`RUF100`); mypy does the same through `warn_unused_ignores`. mypy does not check `tests/` (see `pyproject.toml`), so do not add `type: ignore` there. Prefer typing the code properly over a marker.
