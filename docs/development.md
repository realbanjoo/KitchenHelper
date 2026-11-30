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
overrides pass `*args, **kwargs` through). mypy runs in strict mode on `services`, `measures`, `csv_io`, `github_source`, `seeding`, `backups` and `kitchenhelper.env`, and at default strictness elsewhere.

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
