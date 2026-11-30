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
| Update French text | `uv run python manage.py makemessages -l fr --no-location --no-obsolete --ignore=.venv --ignore=.claude --ignore=staticfiles --ignore=tests`, fill in the empty `msgstr` entries in `locale/fr/LC_MESSAGES/django.po`, then `uv run python manage.py compilemessages` |

Translations need GNU gettext (`apt-get install gettext`). `ruff format` and ruff's `I` rules replace black and isort: same output, one tool.

## Layout

Flat Django apps at the repository root:

- `core`: shell templates, health check, manifest, shared errors and helpers.
- `accounts`: users, sign-in, password rules, admin seeding.
- `households`: households, membership, moderators, invitations.
- `catalog`: ingredients, tools, quantity model, CSV import and export, seeding.
- `inventory`: household stock, expiry, custom items, dishes, history and the tool list.
- `recipes`: catalog and household recipes, scaling, copying and the recipe form.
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

## Inventory (`inventory/`)

- **Stock is a set of lines (lots).** Each purchase is its own `StockItem` with its own place and expiry date. A line is an ingredient (catalog or household custom) or a dish counted in portions (`kind`). Amounts are in the ingredient's unit (g, ml, item); level items hold a level instead of an amount.
- **Rules live in three modules.** `services.py` puts food in (add, edit, custom items, dishes), `removal.py` takes it out (use, move with splitting, discard), `tools.py` keeps the tool list. Every function starts with `check_access`, re-reads the line with `locked_item` (locked, and only if it is in the same household) and writes a `StockEvent`.
- **Pure helpers** (no database): `defaults.py` (display, expiry state, suggestions, `is_default`) and `search.py` (accent-insensitive name search).
- **Amount lines at zero are deleted; level lines stay at "out"** (the grocery list will read that as "needs buying").
- **Pages** inherit `StockPageView` (it uses `HouseholdMemberRequiredMixin`) and every query filters by `self.household`. A line or custom item of another household is a 404.
- **The tab bar** (`households/_tabs.html`) is added by extending `households/household_base.html` and setting `active_tab`.

## Recipes (`recipes/`)

- **One `Recipe` model for both kinds.** A catalog recipe has `household` empty, a unique `key` and both names. A household recipe has a household, no key, and keeps its single-language text in the `_en` fields (display falls back to the other language when one is blank).
- **Lines are in each ingredient's own unit** (g, ml, count). "By feel" ingredients have no amount. The optional display measure (for example "3 pots") is shown beside the exact amount. Scaling by servings is display-only: `scaling.py` does the arithmetic and rounds sensibly; nothing is saved.
- **Rules live in `services.py`** (`create_recipe`, `update_recipe`, `delete_recipe`, `copy_to_household`); `queries.py` builds the read models for the pages; `forms.py` turns the four forms (header plus ingredient, step and tool rows) into one `RecipeInput`. Rows left blank are ignored; typed names are resolved in either language, without accents.
- **Catalog recipes load whole from four CSV files** (`csv_io.py`, `seeding.py`) after the ingredients and tools, and are never overwritten. A recipe with one bad line is rejected whole and reported. They cannot be edited in the app: a household copies one and edits the copy.
- **Limits** (500 recipes per household, 80 ingredient lines, 80 steps, 30 tools per recipe) are in `services.py`.
- **Admin:** `recipes/admin.py` lists only catalog recipes and offers no household-only fields.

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
overrides pass `*args, **kwargs` through). mypy runs in strict mode on `services`, `recipes`, `measures`, `csv_io`, `github_source`, `seeding`, `backups` and `kitchenhelper.env`, and at default strictness elsewhere.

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
