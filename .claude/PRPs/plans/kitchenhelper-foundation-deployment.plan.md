# Plan: KitchenHelper Foundation and Deployment (PRD Phase 1)

## Summary
Build the base of KitchenHelper: a Django web app packaged to start with one command on any VM (Docker Compose), with login/password sign-in and password reset by email, a seeded admin, households with moderators and 24-hour invitation links, a French/English interface, a bilingual ingredient and tool catalog seeded from CSV files in a private GitHub repository, the quantity model, and a nightly SQLite backup with a tested restore. This phase also fixes the technology stack, which the PRD deferred to planning.

## User Story
As a friend running KitchenHelper for my household, I want to start the server with one command, sign in, create a household, invite others by link and use the app in French or English, so that later phases (inventory, recipes, meal plans, grocery lists) have a safe, private base to build on.

## Problem → Solution
Empty repository (only the PRD and `starter-catalog/` data) → a deployable, tested foundation: accounts, households, bilingual catalog, backups and docs, ready for Phase 2 and Phase 3 to add features on top.

## Metadata
- **Complexity**: XL. Implement in six checkpoints (A to F), one commit each, so each checkpoint leaves a working app.
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 1 - Foundation and deployment
- **Estimated Files**: about 85 (about 45 source, about 30 tests, about 10 deployment and docs)

---

## UX Design

### Before
```
┌─────────────────────────────────────────┐
│ No application. The repository holds a  │
│ PRD and starter-catalog/ CSV files.     │
└─────────────────────────────────────────┘
```

### After
```
 Operator (once)                      Users (daily, phone browser)
┌──────────────────────────┐        ┌───────────────────────────────┐
│ cp .env.example .env     │        │ Sign in (email + password)    │
│ edit secrets, admin, mail│        │   └─ first login: must change │
│ docker compose up -d     │        │      password                 │
│  └ migrate                │        │ My households                 │
│  └ create first admin     │        │   [ Casa Dupont        ▸ ]    │
│  └ load starter catalog   │        │   [ + New household ]         │
│  └ start web + nightly    │        │ Household: Casa Dupont        │
│    backup                 │        │   Members: Ana (moderator)    │
└──────────────────────────┘        │            Marc (member) [⋯]  │
                                     │   [ Create invite link ]      │
 Invitee                             │   link valid 24 hours         │
┌──────────────────────────┐        │ Language: EN | FR             │
│ opens /join/<token>/     │        └───────────────────────────────┘
│ signs up (or signs in)   │
│ joins the household      │
└──────────────────────────┘
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Deployment | None | `docker compose up -d` | Copy `.env.example` to `.env` first |
| First admin | None | Seeded from env, forced password change | Password variable removed after first login |
| Sign-up | None | Only through an invitation link (admins can also create accounts in the admin site) | No open registration |
| Households | None | Create, invite, promote, demote, remove | Always at least one moderator |
| Language | None | EN/FR switch, remembered per user | Catalog names shown in the active language |
| Catalog | None | Seeded from GitHub CSV, editable by admins | Never overwritten by seeding |
| Backups | None | Nightly SQLite backup, 14 kept | Off-VM copy is documented, not automated |

---

## Mandatory Reading

The codebase has no application code, so the implementer needs these files.

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 (critical) | `.claude/PRPs/prds/kitchenhelper.prd.md` | all | Source of requirements, decisions log and risks |
| P0 (critical) | `starter-catalog/README.md` | all | Contract for the CSV files the seeding step reads |
| P0 (critical) | `starter-catalog/ingredients.csv`, `tools.csv` | header + 5 rows each | Exact column names and value sets |
| P1 (important) | `.claude/rules/ecc/python/coding-style.md`, `testing.md`, `security.md`, `patterns.md` | all | Python conventions the project enforces |
| P1 (important) | `.claude/rules/ecc/common/coding-style.md`, `testing.md`, `security.md`, `code-review.md` | all | Immutability, file size, TDD, 80% coverage, security checklist |
| P2 (reference) | Skills `django-patterns`, `django-security`, `django-tdd`, `django-verification` | - | Django-specific guidance available in this project |

## External Documentation

Verified in this planning session (web search): Django versions, GitHub contents API, SQLite backup. Other rows are from general knowledge and must be checked against current docs when implementing.

| Topic | Source | Key Takeaway |
|---|---|---|
| Django support | https://www.djangoproject.com/download/ | 5.2 LTS gets security fixes until April 2028; 6.2 LTS due April 2027. Use 5.2 LTS now. |
| Django custom user, auth views, i18n, deployment checklist | docs.djangoproject.com (5.2) | Set `AUTH_USER_MODEL` before the first migration. Run `check --deploy`. (not verified here) |
| GitHub contents API | https://docs.github.com/en/rest/repos/contents | `GET /repos/{owner}/{repo}/contents/{path}` with `Accept: application/vnd.github.raw+json` returns raw file text. Fine-grained token needs repository permission "Contents: read". Unauthenticated access works only for public repositories. |
| SQLite backup | Python docs `sqlite3.Connection.backup` | Use the online backup API, not a file copy, for a database in WAL mode. Test every restore. |
| SQLite in Django | Django 5.1+ `DATABASES["default"]["OPTIONS"]` | `init_command` and `transaction_mode` options exist for SQLite (verify on 5.2). |
| django-ratelimit, whitenoise, gunicorn, uv in Docker | their docs | Pin versions through `uv.lock`. (not verified here) |

---

## Patterns to Mirror

No application code exists yet. The snippets below are real excerpts from the project's rules (SOURCE given) or conventions this plan establishes (marked ESTABLISH). New code must follow them from the first commit.

### IMMUTABLE_VALUE_OBJECTS
// SOURCE: `.claude/rules/ecc/python/coding-style.md`
```python
from dataclasses import dataclass

@dataclass(frozen=True)
class User:
    name: str
    email: str
```
Use frozen dataclasses for value objects (quantities, seed reports, parse results). Django models are the only mutable objects.

### SECRETS_FROM_ENVIRONMENT
// SOURCE: `.claude/rules/ecc/python/security.md`
```python
api_key = os.environ["OPENAI_API_KEY"]  # Raises KeyError if missing
```
ESTABLISH: `kitchenhelper/env.py` exposes `required(name)` that raises `ImproperlyConfigured` naming the variable, never its value.

### NAMING_CONVENTION (ESTABLISH)
- Flat Django apps at the repository root: `core`, `accounts`, `households`, `catalog`, `backups`; project package `kitchenhelper`.
- Modules `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE`, enums `StrEnum` with lowercase string values that match the CSV values.
- Business rules live in `services.py` (plain functions, `transaction.atomic`, type annotations on every signature); views stay thin.
- Domain errors derive from `DomainError` (`core/errors.py`) and carry a translatable message.

### ERROR_HANDLING (ESTABLISH)
```python
class DomainError(Exception):
    """Raised when a business rule is broken; the message is safe to show a user."""

class LastModeratorError(DomainError): ...
```
Views catch `DomainError`, add a `messages.error(...)` and redirect. Never swallow exceptions silently. Log details server side; user-facing text never includes tokens, passwords or stack traces.

### LOGGING_PATTERN (ESTABLISH)
```python
logger = logging.getLogger(__name__)
logger.info("catalog seeded", extra={"ingredients_added": report.ingredients_added})
```
Use `logging`, never `print()` (project rule). Never log passwords, tokens, invitation links or reset links.

### SERVICE_PATTERN (ESTABLISH)
```python
@transaction.atomic
def demote_moderator(*, actor: User, household: Household, target: User) -> Membership:
    require_moderator_or_admin(actor, household)
    ...
```
Keyword-only arguments, explicit actor, rules enforced in one place, returns the new state.

### TEST_STRUCTURE (ESTABLISH)
```python
@pytest.mark.unit
def test_demoting_the_last_moderator_is_refused(household_with_one_moderator):
    # Arrange
    ...
    # Act / Assert
    with pytest.raises(LastModeratorError):
        demote_moderator(actor=..., household=..., target=...)
```
pytest + pytest-django, `@pytest.mark.unit|integration|e2e`, Arrange-Act-Assert, descriptive names, tests in `tests/<app>/`.

---

## Files to Change

All are CREATE unless stated.

| File | Action | Justification |
|---|---|---|
| `pyproject.toml`, `uv.lock`, `manage.py`, `.gitignore`, `.dockerignore` | CREATE | Project, dependency and tool configuration |
| `README.md` | UPDATE | Replace the stub with overview and quickstart |
| `kitchenhelper/{__init__,settings,env,urls,wsgi}.py` | CREATE | Project configuration |
| `core/` (`apps`, `views`, `urls`, `middleware`, `net`, `errors`, `templatetags/kh_i18n.py`, templates `base.html` `home.html`, static `app.css` `manifest.webmanifest` `icons/`) | CREATE | Shell, health check, PWA, language, shared errors |
| `accounts/` (`models`, `managers`, `forms`, `views`, `urls`, `middleware`, `services`, `admin`, `management/commands/seed_admin.py`, migrations, templates) | CREATE | Users, login, forced password change, resets, admin tools |
| `households/` (`models`, `errors`, `services`, `mixins`, `forms`, `views`, `urls`, `admin`, migrations, templates) | CREATE | Households, moderators, invitations, isolation |
| `catalog/` (`models`, `measures`, `csv_io`, `github_source`, `seeding`, `forms`, `admin`, `management/commands/seed_catalog.py`, migrations, admin import template) | CREATE | Ingredient and tool catalog, quantity model, seeding, import/export |
| `backups/` (`services`, `scheduler`, `management/commands/{backup_db,restore_db,backup_scheduler}.py`) | CREATE | Nightly backup and restore |
| `locale/fr/LC_MESSAGES/django.po` | CREATE | French translations |
| `Dockerfile`, `docker-compose.yml`, `.env.example`, `deploy/entrypoint.sh`, `deploy/Caddyfile.example` | CREATE | One-command deployment |
| `scripts/make_icons.py`, `scripts/smoke_test.sh`, `scripts/restore_rehearsal.sh` | CREATE | Icons, deployment smoke test, restore rehearsal |
| `.github/workflows/ci.yml` | CREATE | Automatic checks on every push |
| `CLAUDE.md` | CREATE | Short pointer to the written conventions for coding agents |
| `docs/deployment.md`, `docs/operations.md`, `docs/development.md` | CREATE | Operator and developer documentation |
| `tests/` (about 30 files) and `tests/conftest.py` | CREATE | Unit, integration and one browser test |
| `.claude/PRPs/prds/kitchenhelper.prd.md` | UPDATE | Phase status, plan link, stack decision |

## NOT Building

- Inventory, prepared meals and the household tool list (Phase 2); recipes, display measures, `recipes.csv` seeding and user workbook import/export (Phase 3); meal plan (4); grocery list (5); suggestions (6).
- Google sign-in, open registration, admin demotion, an admin action log, a "download backup" button, offline mode, barcode scanning.
- Postgres support beyond reading `KH_DATABASE_URL`; automated off-VM copy (documented only).
- Rate limiting by anything beyond login, password reset request and invitation acceptance.

---

## Step-by-Step Tasks

Follow TDD in every task: write the tests, see them fail, implement, see them pass. Commit at the end of each checkpoint.

### CHECKPOINT A - Skeleton, configuration, deployment shell

### Task 1: Project scaffolding
- **ACTION**: Create the Python project and tool configuration.
- **IMPLEMENT**: `uv init --app`, Python 3.13. Runtime dependencies: `django~=5.2`, `gunicorn`, `whitenoise`, `dj-database-url`, `requests`, `django-ratelimit`. Dev: `pytest`, `pytest-django`, `pytest-cov`, `pytest-env`, `responses`, `ruff`, `bandit`, `mypy`, `django-stubs`, `types-requests`. `pyproject.toml`: ruff (line length 100; rules `E,F,I,UP,B,N,S,ANN,DJ`, ignore `S101` in tests, `ANN` off in migrations), pytest (`DJANGO_SETTINGS_MODULE=kitchenhelper.settings`, markers `unit integration e2e`, `env` entries for test settings, `addopts = --strict-markers`), coverage (`fail_under = 80`, omit migrations), mypy (`django-stubs` plugin; strict mode for the `services`, `measures`, `csv_io`, `github_source`, `seeding` and `backups` modules, default strictness elsewhere, tightened later; fall back to pyright if the plugin proves troublesome). `.gitignore`: `.env`, `data/`, `backups/`, `*.mo`, `.venv`, `staticfiles/`.
- **MIRROR**: NAMING_CONVENTION, python `coding-style.md` (ruff replaces black and isort: `ruff format` and the `I` rules give the same output with one tool; note this in `docs/development.md`).
- **IMPORTS**: n/a
- **GOTCHA**: Pin Django to the 5.2 series; `uv.lock` is committed and the Docker build uses `--frozen`. `*.mo` is ignored, so translations are compiled at build and test time.
- **VALIDATE**: `uv sync && uv run ruff check . && uv run mypy . && uv run pytest --collect-only` exit 0.

### Task 2: Environment helpers and settings
- **ACTION**: Write `kitchenhelper/env.py` and `settings.py` (tests first in `tests/test_settings.py`).
- **IMPLEMENT**: `required`, `optional`, `flag`, `csv_list` helpers. Settings read: `KH_SECRET_KEY` (required), `KH_ALLOWED_HOSTS` (required), `KH_CSRF_TRUSTED_ORIGINS`, `KH_DEBUG` (false), `KH_HTTPS` (false: secure cookies, HSTS), `KH_BEHIND_PROXY` (false: `SECURE_PROXY_SSL_HEADER`), `KH_TIME_ZONE` (UTC), `KH_DATA_DIR`, `KH_DATABASE_URL` (default SQLite file in the data dir), `KH_EMAIL_*` (console backend with a logged warning when `KH_EMAIL_HOST` is unset), plus the catalog, backup and admin variables used later. SQLite options: WAL, `synchronous=NORMAL`, `busy_timeout`, `transaction_mode=IMMEDIATE`. `AUTH_USER_MODEL="accounts.User"`, whitenoise, `PASSWORD_RESET_TIMEOUT=86400`, `LANGUAGES`, `LOCALE_PATHS`, `SECURE_*` headers, password validators.
- **MIRROR**: SECRETS_FROM_ENVIRONMENT, IMMUTABLE_VALUE_OBJECTS (no mutable module-level config objects).
- **IMPORTS**: `os`, `pathlib`, `dj_database_url`, `django.core.exceptions.ImproperlyConfigured`.
- **GOTCHA**: Verify the SQLite `OPTIONS` keys on the installed Django. `:memory:` test databases ignore WAL, so assert the pragma in a test that uses a temp file. Error messages name the missing variable, never print values.
- **VALIDATE**: `uv run pytest tests/test_settings.py` (missing secret key raises; WAL pragma is `wal`); `uv run python manage.py check`.

### Task 3: Core app (home, health, PWA, shell)
- **ACTION**: Create the `core` app.
- **IMPLEMENT**: `GET /` redirects to the households list or login; `GET /healthz` runs `SELECT 1` and returns JSON 200 or 503 without auth; `GET /sw.js` serves a minimal pass-through service worker (root scope); `static/manifest.webmanifest` (name, `display: standalone`, theme colour, 192 and 512 icons); `scripts/make_icons.py` writes solid-colour PNG icons with the standard library (`zlib`, `struct`); `templates/base.html` mobile-first (viewport meta, 16px gutter, no horizontal scroll, header with language switch and sign-out); `core/net.py: client_ip(request)` honouring `X-Forwarded-For` only when `KH_BEHIND_PROXY` is true; `core/errors.py: DomainError`.
- **MIRROR**: NAMING_CONVENTION, ERROR_HANDLING.
- **IMPORTS**: `django.db.connection`, `django.http.JsonResponse`.
- **GOTCHA**: The service worker must be served from `/` (not `/static/`) to control the whole origin. Do not cache authenticated pages. Offline mode is out of scope.
- **VALIDATE**: tests for health 200 and 503 (patched connection), manifest is valid JSON with required keys, `/sw.js` has a JavaScript content type, `client_ip` ignores the header unless behind a proxy.

### Task 4: Internationalisation scaffolding
- **ACTION**: French and English from the start.
- **IMPLEMENT**: `LocaleMiddleware` after sessions; `core/middleware.UserLanguageMiddleware` activates `user.language` for signed-in users; `core.views.set_language` (POST) wraps Django's `set_language` and also saves `user.language`; template filter `localized_name` (French name when the active language is `fr`, otherwise English); `locale/fr/LC_MESSAGES/django.po` created with `makemessages`.
- **MIRROR**: NAMING_CONVENTION.
- **IMPORTS**: `django.utils.translation`.
- **GOTCHA**: `makemessages` and `compilemessages` need GNU gettext (`apt-get install gettext`; the Dockerfile build stage installs it). Add a session fixture that runs `compilemessages` once.
- **VALIDATE**: test that a French-preferring user sees a French string on the login page, the switch persists to `user.language`, and `localized_name` falls back to English.

### Task 5: Container packaging
- **ACTION**: Dockerfile, entrypoint, compose, environment template.
- **IMPLEMENT**: Multi-stage Dockerfile (builder installs `gettext` and runs `uv sync --frozen --no-dev`, `compilemessages`, `collectstatic`); runtime image non-root (uid 10001) with `/data` and `/backups` created and owned by that user so named volumes inherit ownership; `HEALTHCHECK` with `python -c "urllib.request..."`. `deploy/entrypoint.sh`: `set -eu`, `migrate --noinput`, `seed_admin`, `seed_catalog` (failure logged, never fatal), `exec gunicorn kitchenhelper.wsgi --workers ${KH_WEB_WORKERS:-2} --bind 0.0.0.0:8000 --access-logfile -`. `docker-compose.yml`: `web`, `backup` (same image, command `python manage.py backup_scheduler`, entrypoint overridden so it does not migrate), optional `caddy` under the `https` profile, named volumes `kh-data` and `kh-backups`. `.env.example` lists every `KH_*` variable with comments and no real secrets. `deploy/Caddyfile.example` terminates HTTPS for `${KH_DOMAIN}`.
- **MIRROR**: SECRETS_FROM_ENVIRONMENT.
- **IMPORTS**: n/a
- **GOTCHA**: Two containers share the SQLite file through one local named volume (same host, so WAL shared memory works); never put it on a network share. `seed_admin` and `seed_catalog` do not exist yet at this checkpoint: the entrypoint guards each call so the image runs from Checkpoint A.
- **VALIDATE**: `docker compose config` valid; `docker compose build`; `docker compose up -d` then `curl -fsS localhost:8000/healthz`.

### Task 5a: Continuous integration
- **ACTION**: Add a GitHub Actions workflow that runs the same checks as the validation commands on every push and pull request.
- **IMPLEMENT**: `.github/workflows/ci.yml` with `permissions: contents: read`. Job `checks`: checkout, install `uv` and Python 3.13, `apt-get install gettext`, `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy .`, `bandit`, `manage.py check`, `makemigrations --check --dry-run`, `compilemessages`, `pytest -m "not e2e"` with the coverage gate. Job `docker`: `docker build .` and `docker compose config`. No secrets are used (tests take their settings from `pytest-env` and mock GitHub).
- **MIRROR**: SECRETS_FROM_ENVIRONMENT.
- **IMPORTS**: n/a
- **GOTCHA**: Pin third-party actions to full commit SHAs. Never echo environment values. Keep the browser test and the Docker smoke scripts out of CI, because they need a browser and a Docker daemon.
- **VALIDATE**: Push the branch and confirm the first run is green; the same commands must pass locally.

### Task 5b: Written conventions for agents and developers
- **ACTION**: Write the conventions down before the first feature.
- **IMPLEMENT**: First version of `docs/development.md` and a short root `CLAUDE.md` that points to it. Contents: commands (run, test, lint, type check, migrate, messages); layout (flat apps, `services.py`, thin views); the service pattern with a worked example; error handling and logging rules; the household access rule (views use the mixin once it exists); testing rules (TDD, markers, Arrange-Act-Assert, 80% gate); typing policy (annotations everywhere, mypy strict on the listed modules); security rules (no secrets in code, no `print`); definition of done (all checks pass, review by `code-reviewer`, plus `security-reviewer` for sign-in, input, uploads and external calls, one commit per checkpoint); a "do not" list (no raw SQL built from strings, no business rules in views, no mutation of shared objects).
- **MIRROR**: every pattern in "Patterns to Mirror".
- **IMPORTS**: n/a
- **GOTCHA**: Keep it short enough to be read every session (aim for under 250 lines). When a pattern changes, update the document in the same commit.
- **VALIDATE**: Every command in the document runs, and someone unfamiliar with the project can add a trivial view and test by following only this file.

### CHECKPOINT B - Accounts

### Task 6: User model and manager
- **ACTION**: Custom user keyed on email.
- **IMPLEMENT**: `User(AbstractBaseUser, PermissionsMixin)`: `email` (unique case-insensitively through `UniqueConstraint(Lower("email"))`), `display_name`, `language` (choices from `LANGUAGES`), `is_active` (False means blocked), `is_staff`, `must_change_password` (default False), `date_joined`. `USERNAME_FIELD="email"`. `UserManager.create_user/create_superuser` normalise email to lowercase. Property `is_admin` is `is_staff and is_superuser`. Initial migration `0001` created before any other app's migration.
- **MIRROR**: SERVICE_PATTERN, TEST_STRUCTURE.
- **IMPORTS**: `django.contrib.auth.models`, `django.db.models.functions.Lower`.
- **GOTCHA**: `AUTH_USER_MODEL` must exist before the first `migrate`. Email must be required and unique now so a later Google sign-in can link to it.
- **VALIDATE**: tests for case-insensitive uniqueness, lowercase normalisation, superuser flags; `uv run python manage.py makemigrations --check`.

### Task 7: Login, logout, forced password change
- **ACTION**: Authentication views and the first-login rule.
- **IMPLEMENT**: Django `LoginView` (email label), `LogoutView` (POST), `PasswordChangeView` subclass that clears `must_change_password` and rejects a new password equal to the old one. `ForcePasswordChangeMiddleware` redirects signed-in users with the flag to the change page except for logout, language switch, static and health URLs. Blocked users cannot sign in (generic message).
- **MIRROR**: ERROR_HANDLING.
- **IMPORTS**: `django.contrib.auth.views`.
- **GOTCHA**: The middleware must also protect the Django admin. Keep the allow-list explicit and tested.
- **VALIDATE**: integration tests: flagged user is redirected from `/households/` and the admin; after changing the password the flag is cleared; same password refused; blocked user refused.

### Task 8: Password reset by email, and admin reset link
- **ACTION**: Reset flow plus the fallback you approved.
- **IMPLEMENT**: Django `PasswordReset*` views with English and French templates; the confirm view clears `must_change_password`. `accounts/services.py: build_reset_link(request, user) -> str` using `default_token_generator` and `urlsafe_base64_encode`.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `django.contrib.auth.tokens.default_token_generator`, `django.utils.http`.
- **GOTCHA**: Never reveal whether an email exists. Links expire after `PASSWORD_RESET_TIMEOUT` and after use. Do not log the link.
- **VALIDATE**: tests that the mail goes out for an active user only, a link works once, an expired token fails, the admin-built link sets a new password.

### Task 9: `seed_admin` command
- **ACTION**: Create the first admin at deployment.
- **IMPLEMENT**: Reads `KH_ADMIN_EMAIL`, `KH_ADMIN_NAME`, `KH_ADMIN_PASSWORD`. If any superuser exists, do nothing. Otherwise all three must be present or the command exits non-zero with a message naming the missing variable; the password goes through `validate_password`; the new user has `must_change_password=True`. The password is never printed or logged.
- **MIRROR**: SECRETS_FROM_ENVIRONMENT, LOGGING_PATTERN.
- **IMPORTS**: `django.contrib.auth.password_validation`.
- **GOTCHA**: Idempotent across restarts. Document removing `KH_ADMIN_PASSWORD` from `.env` after the first login.
- **VALIDATE**: tests for creation, second run is a no-op, missing variable fails, weak password fails, output contains no password.

### Task 10: Admin tools for users
- **ACTION**: Register users in the Django admin with the admin-only operations.
- **IMPLEMENT**: Actions "Block", "Unblock", "Promote to admin" (sets `is_staff` and `is_superuser`), "Show password reset link" (shown only to the acting admin). Admins cannot block themselves. Only superusers can use the actions.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `django.contrib.admin`.
- **GOTCHA**: Admin demotion is intentionally not built. Blocking must not delete memberships.
- **VALIDATE**: tests that a staff non-superuser cannot run the actions, self-block is refused, promotion grants admin access.

### Task 11: Rate limiting
- **ACTION**: Throttle abuse-prone endpoints.
- **IMPLEMENT**: `django-ratelimit` on login, password reset request and invitation acceptance, keyed by `client_ip` and, for login and reset, also the submitted email. Limits come from settings.
- **MIRROR**: ERROR_HANDLING.
- **IMPORTS**: `django_ratelimit.decorators.ratelimit`.
- **GOTCHA**: The default cache is per process, so the effective limit is per gunicorn worker; acceptable at this scale and documented. Behind a proxy `client_ip` must see the real address or everyone shares one limit.
- **VALIDATE**: tests that the sixth login attempt in the window is refused and that a different IP is unaffected.

### CHECKPOINT C - Households

### Task 12: Household models and membership rules
- **ACTION**: Models and services, tests first.
- **IMPLEMENT**: `Household(id UUID pk, name, created_by, created_at)`, `Membership(household, user, role in moderator|member, joined_at)` with `UniqueConstraint(household, user)`. Services: `create_household`, `leave_household`, `remove_member`, `promote_to_moderator`, `demote_moderator`. Rules: only a moderator of that household or an admin may act; a household always keeps at least one moderator (`LastModeratorError` when the last moderator is demoted, removed or leaves); admins bypass household membership checks.
- **MIRROR**: SERVICE_PATTERN, ERROR_HANDLING, TEST_STRUCTURE.
- **IMPORTS**: `uuid`, `django.db.transaction`.
- **GOTCHA**: Use UUID keys so household URLs can't be enumerated. Check the invariant inside the transaction and lock the household's membership rows with `select_for_update` (a no-op on SQLite, correct on Postgres later).
- **VALIDATE**: unit and integration tests for each rule, including a user in two households with different roles.

### Task 13: Invitations
- **ACTION**: 24-hour single-use invitation links.
- **IMPLEMENT**: `Invitation(household, token_hash unique, created_by, created_at, expires_at, used_at, used_by)`. `create_invitation` returns the model and the raw token (`secrets.token_urlsafe(32)`); only the SHA-256 hash is stored. `INVITATION_TTL = timedelta(hours=24)` as a named constant. `accept_invitation(token, user)` and `accept_invitation_as_new_user(token, email, display_name, password, language)` validate expiry, single use and "already a member" inside one transaction.
- **MIRROR**: SERVICE_PATTERN, SECRETS_FROM_ENVIRONMENT.
- **IMPORTS**: `hashlib`, `secrets`, `django.utils.timezone`.
- **GOTCHA**: Single use is the planning decision (safer than a reusable link). Compare through a hash lookup. Clock-dependent tests inject `now`.
- **VALIDATE**: tests for valid, expired (at 24h plus one second), reused, unknown, already-member, and the stored value never equals the raw token.

### Task 14: Isolation primitives and the household views
- **ACTION**: Household list, create and detail views behind a membership guard.
- **IMPLEMENT**: `households/mixins.py: HouseholdMemberRequiredMixin` resolves `<uuid:household_id>`, returns 404 (not 403) when the user is not a member and not an admin, and exposes `self.household` and `self.membership`. Later phases reuse it for every household-scoped page. Views: `/households/`, `/households/new/`, `/h/<uuid>/`. Templates in English and French.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `django.contrib.auth.mixins.LoginRequiredMixin`, `django.shortcuts.get_object_or_404`.
- **GOTCHA**: 404 for non-members avoids revealing which households exist. The mixin, not each view, enforces access.
- **VALIDATE**: integration test: two households with different members; each member sees only their own; direct URLs to the other household return 404; an admin sees both.

### Task 15: Invitation and sign-up flow
- **ACTION**: Create the link and let the invitee join.
- **IMPLEMENT**: `POST /h/<uuid>/invite/` (moderators and admins) creates an invitation and shows the full link once; `GET/POST /join/<token>/` shows sign-up for visitors, a confirm button for signed-in users, and a clear message for expired, used or unknown links. Sign-up is only possible through this page (no open registration).
- **MIRROR**: ERROR_HANDLING.
- **IMPORTS**: `django.contrib.messages`.
- **GOTCHA**: Show the raw link only on the response to the creating POST; it can't be recovered later. Rate limit this endpoint (Task 11). Never include the token in logs.
- **VALIDATE**: end-to-end test: moderator invites, new user signs up through the link, lands in the household; the same link then fails.

### Task 16: Member management views
- **ACTION**: Promote, demote, remove and leave.
- **IMPLEMENT**: POST endpoints under `/h/<uuid>/members/<id>/` and `/h/<uuid>/leave/`, each calling the service and reporting `DomainError` through messages. Buttons appear only for moderators.
- **MIRROR**: ERROR_HANDLING.
- **IMPORTS**: n/a
- **GOTCHA**: All mutations are POST with CSRF. A member cannot act on another household's membership even with a forged id.
- **VALIDATE**: tests including forged ids across households and the last-moderator refusal in the interface.

### Task 17: Admin for households
- **ACTION**: Admin sees and does everything.
- **IMPLEMENT**: Admin classes for `Household` (member count column, "no members" filter, delete incl. empty ones), `Membership` (inline, role editing), `Invitation` (read only). Admins can also assign a moderator to any household from the admin.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `django.contrib.admin`.
- **GOTCHA**: Admin edits must go through the same invariants where practical; deleting a household cascades its memberships and invitations.
- **VALIDATE**: tests that the empty filter lists only empty households and an admin can assign a moderator.

### CHECKPOINT D - Catalog

### Task 18: Quantity model
- **ACTION**: `catalog/measures.py`, tests first.
- **IMPLEMENT**: `StrEnum`s `MeasureType` (`weight`, `volume`, `count`, `level`), `StorageLocation` (`fridge`, `freezer`, `cellar`, `pantry`), `Level` (`full`, `a_lot`, `a_bit`, `almost_empty`, `out`); `UNIT_FOR` mapping (`g`, `ml`, `item`, `level`); frozen `Quantity` with validation (amounts are non-negative `Decimal` to 3 places; level quantities carry a `Level`, not a number) and `step_down(level)`.
- **MIRROR**: IMMUTABLE_VALUE_OBJECTS.
- **IMPORTS**: `decimal`, `enum`, `dataclasses`.
- **GOTCHA**: Count quantities may be fractions (0.25 of a garlic head). Level steps are a proposal in the PRD; keep them in one constant so they can change.
- **VALIDATE**: unit tests for each type, invalid combinations, `step_down` from `out`.

### Task 19: Catalog models and admin
- **ACTION**: `Ingredient` and `Tool`.
- **IMPLEMENT**: `Ingredient(key slug unique, name_en, name_fr, measure_type, unit, default_location, default_shelf_life_days null, default_pack_size Decimal null, always_available, timestamps)`; `Tool(key, name_en, name_fr)`. Database check constraints: both names non-empty. `clean()`: unit matches the measure type; level and always-available ingredients have no pack size. `name_for(language)`. Admin with search, filters and ordering.
- **MIRROR**: NAMING_CONVENTION.
- **IMPORTS**: `catalog.measures`.
- **GOTCHA**: Both names are required for every catalog row, in the database and in forms. `key` is the stable identity for seeding and later recipe references; make it read-only after creation in the admin.
- **VALIDATE**: model tests for constraints and `clean()`; admin test that an admin can edit shelf life and location.

### Task 20: CSV parsing, validation and export
- **ACTION**: `catalog/csv_io.py`, tests first.
- **IMPLEMENT**: `parse_ingredients(text)` and `parse_tools(text)` return a frozen `ParseResult(rows, errors)` where `errors` are `RowError(line, field, message)`; read with `utf-8-sig`; require the headers from `starter-catalog/README.md`; validate enums, integers and decimals, duplicate keys in the file, both names; `always_available` optional (default false). Export writes the same columns; `sanitize_cell` prefixes a single quote to any cell starting with `=`, `+`, `-`, `@`, tab or carriage return, and import strips that quote again.
- **MIRROR**: IMMUTABLE_VALUE_OBJECTS, ERROR_HANDLING.
- **IMPORTS**: `csv`, `io`.
- **GOTCHA**: Reject files over 2 MB. Round trip must be lossless: export then import yields identical rows. Run the real `starter-catalog/*.csv` files through the parser in a test; they must produce no errors (116 ingredients, 23 tools).
- **VALIDATE**: unit tests for each error type, formula-injection escaping, round trip, and the starter files.

### Task 21: GitHub source and seeding
- **ACTION**: `catalog/github_source.py`, `seeding.py`, `seed_catalog` command.
- **IMPLEMENT**: `CatalogSource` (frozen) from `KH_CATALOG_GITHUB_REPO`, `_PATH`, `_REF` (empty means the default branch, the latest), `_TOKEN`; or a local directory from `KH_CATALOG_DIR`. `fetch_text` calls `GET https://api.github.com/repos/{repo}/contents/{path}/{file}` with `Accept: application/vnd.github.raw+json`, `Authorization: Bearer <token>`, `X-GitHub-Api-Version`, a `User-Agent`, a timeout, and a size cap. `seed_catalog(source) -> SeedReport` (frozen) fetches datasets through an ordered `DATASETS` registry (`ingredients.csv` then `tools.csv` now; `recipes.csv`, `recipe_ingredients.csv`, `recipe_steps.csv` and `recipe_tools.csv` are added in Phase 3 once the recipe models exist; the private repository holds all six files and Phase 1 simply doesn't read the recipe files), adds rows whose `key` is new inside a transaction, skips existing keys, reports invalid rows and continues with valid ones. The command exits 0 and logs a warning when the source is unreachable (so startup is never blocked); `--strict` exits non-zero. With no source configured it logs "no catalog source configured" and exits 0.
- **MIRROR**: SECRETS_FROM_ENVIRONMENT, LOGGING_PATTERN, ERROR_HANDLING.
- **IMPORTS**: `requests`, `catalog.csv_io`.
- **GOTCHA**: GitHub returns 404 for a private repository the token cannot see, so error text says "not found or token lacks access". Never include the token in messages or logs (test it). Seeding must never update existing rows. This is verified against a mocked API here; a real private repository needs one manual check (see Validation).
- **VALIDATE**: tests with `responses`: success, 401, 404, timeout, oversize body, re-run adds nothing, edited row not overwritten, invalid row reported, token absent from every log record, a repository that also contains the recipe files seeds ingredients and tools exactly as before.

### Task 22: Admin import, export and retry
- **ACTION**: Admin pages for catalog files.
- **IMPLEMENT**: Admin actions "Export selected as CSV" for ingredients and tools; an admin view "Import CSV" (upload, validation preview with row errors, option "update existing entries", default off); a button "Fetch from GitHub now" that runs `seed_catalog` and shows the report.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `django.contrib.admin.views.decorators`.
- **GOTCHA**: Check superuser rights in the view itself. Uploads are validated by the parser, never trusted. Updating existing entries is the only place the catalog can be overwritten, and only on purpose.
- **VALIDATE**: tests: export is sanitised; import with errors changes nothing; non-admin gets 403; update option changes shelf life only when ticked.

### CHECKPOINT E - Backup and restore

### Task 23: Backup services
- **ACTION**: `backups/services.py`, tests first.
- **IMPLEMENT**: `create_backup(db_path, backup_dir, now)` uses `sqlite3.connect(db).backup(...)` into a temp file, runs `PRAGMA integrity_check`, then renames atomically to `kitchenhelper-YYYYMMDDTHHMMSSZ.sqlite3`; `prune_backups(backup_dir, keep)`; `restore_backup(file, db_path)` verifies the backup first, moves the current database to `*.before-restore`, removes stale `-wal` and `-shm` files and copies the backup into place. The services refuse to run when the configured database is not SQLite.
- **MIRROR**: IMMUTABLE_VALUE_OBJECTS (return the new path), ERROR_HANDLING.
- **IMPORTS**: `sqlite3`, `pathlib`, `shutil`.
- **GOTCHA**: Never copy the live file. Restore only while the web and backup containers are stopped (documented and checked by the command prompt). Backup files can hold personal data: create them with mode 0600.
- **VALIDATE**: tests: backup while writing, integrity check, prune keeps newest N, restore returns the earlier state, corrupt backup refused.

### Task 24: Backup commands and scheduler
- **ACTION**: Management commands and nightly loop.
- **IMPLEMENT**: `backup_db`, `restore_db --file F --yes`, `backup_scheduler` (loop: sleep until `KH_BACKUP_HOUR` in `KH_TIME_ZONE`, back up, prune to `KH_BACKUP_KEEP`, log errors and carry on). Pure function `seconds_until_next_run(now, hour, tz)` is unit tested.
- **MIRROR**: LOGGING_PATTERN.
- **IMPORTS**: `zoneinfo`, `time`.
- **GOTCHA**: A failed backup must be loud in the logs but must not stop the loop. DST changes must not cause a missed or double run.
- **VALIDATE**: unit tests for `seconds_until_next_run` (before, after, DST day); `docker compose up -d` shows the `backup` service healthy; `docker compose exec backup python manage.py backup_db` produces a file.

### CHECKPOINT F - Documentation, verification, close-out

### Task 25: Documentation
- **ACTION**: Write the operator and developer docs.
- **IMPLEMENT**: `README.md` (what it is, quickstart). `docs/deployment.md`: prerequisites, `.env` walk-through, first start, first login and password change, HTTPS with the Caddy profile or an existing reverse proxy, SMTP setup (and the admin reset link when mail isn't ready), updating. `docs/operations.md`: creating the private catalog repository (copy everything in `starter-catalog/`: the six CSV files and the README) and a fine-grained read-only token limited to that repository, the nightly backup, copying backups off the VM (rsync/rclone example, encryption with `age`), restoring onto a second VM, blocking users, promoting admins, deleting empty households, retrying seeding. `docs/development.md` (first written in Task 5b): finish it with a walkthrough for adding a household-scoped page now that the mixin exists.
- **MIRROR**: n/a
- **IMPORTS**: n/a
- **GOTCHA**: State plainly that admins can see every household's data. Examples use placeholders, never real secrets.
- **VALIDATE**: every command in the docs is executed once in Task 26.

### Task 26: Smoke and restore rehearsal scripts
- **ACTION**: Scripts that prove the PRD success signals.
- **IMPLEMENT**: `scripts/smoke_test.sh`: build, start with a generated `.env`, wait for `/healthz`, check the login page, `manifest.webmanifest`, `/sw.js`, language switch. `scripts/restore_rehearsal.sh`: start instance A, create data, back up, start instance B under a different compose project name with an empty volume, restore, confirm the data.
- **MIRROR**: SECRETS_FROM_ENVIRONMENT (generated secrets, no committed values).
- **IMPORTS**: n/a
- **GOTCHA**: Needs a running Docker daemon; if the planning sandbox has none, run these on a real VM. Clean up volumes and projects the scripts create.
- **VALIDATE**: both scripts exit 0 on a clean machine.

### Task 27: Browser smoke test
- **ACTION**: One end-to-end test of the critical path.
- **IMPLEMENT**: `tests/e2e/test_first_run.py` (marker `e2e`, uses `live_server` and Playwright with the preinstalled Chromium): sign in as the seeded admin, forced password change, create a household, create an invite link, switch to French.
- **MIRROR**: TEST_STRUCTURE.
- **IMPORTS**: `playwright.sync_api`.
- **GOTCHA**: Do not run `playwright install`; launch with the existing Chromium. Keep `deviceScaleFactor` at 1 and tracing off.
- **VALIDATE**: `uv run pytest -m e2e`.

### Task 28: Full validation and close-out
- **ACTION**: Run every command in "Validation Commands", fix findings, update the PRD.
- **IMPLEMENT**: Set the PRD Phase 1 row to `complete` with this plan linked; record coverage; add a Decisions Log row for the stack.
- **MIRROR**: n/a
- **IMPORTS**: n/a
- **GOTCHA**: Run a code review (`code-reviewer`) and a security review (`security-reviewer`: authentication, invitations, file uploads, external calls) before the final commit; fix CRITICAL and HIGH findings.
- **VALIDATE**: All acceptance criteria below are ticked.

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| Settings without secret key | no `KH_SECRET_KEY` | `ImproperlyConfigured` naming the variable | Yes |
| Email uniqueness | `A@x.com` then `a@X.com` | second rejected | Yes |
| Demote last moderator | household with one moderator | `LastModeratorError` | Yes |
| Invitation at 24h + 1s | clock advanced | refused as expired | Yes |
| Invitation reuse | same token twice | second refused | Yes |
| Token storage | any invitation | stored hash differs from raw token | Yes |
| Quantity validation | level with a number | rejected | Yes |
| CSV parse | starter files | zero errors, 116 and 23 rows | No |
| CSV bad row | unknown location | one `RowError` with line number | Yes |
| CSV formula | name starting with `=` | exported with leading quote, imported back unchanged | Yes |
| GitHub 404 | mocked 404 | clear message, no token in text | Yes |
| Re-seed | run twice, edit a row between | no duplicates, edit kept | Yes |
| Backup/restore | write, backup, change, restore | earlier state back | Yes |
| Next backup time | 02:59 and 03:01, DST day | correct seconds | Yes |
| `client_ip` | forwarded header without proxy flag | header ignored | Yes |

### Integration Tests
- Household isolation: two households, members cannot read each other's pages (404), admin can.
- Invite to sign-up to joined household, then link reuse fails.
- Forced password change gates the whole site including the admin.
- Admin actions: block, unblock, promote, reset link, empty-household filter.
- Language switch persists for a signed-in user and shows French catalog names.

### Edge Cases Checklist
- [ ] Empty input (empty CSV, empty household name)
- [ ] Maximum size input (CSV over 2 MB, very long names)
- [ ] Invalid types (text in numeric columns)
- [ ] Concurrent access (two moderators demoting each other at once; two users using one invite)
- [ ] Network failure (GitHub timeout, SMTP down)
- [ ] Permission denied (member managing members, non-admin on admin pages, blocked user)

---

## Validation Commands

### Static Analysis
```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run bandit -r kitchenhelper core accounts households catalog backups -q
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
```
EXPECT: no findings, no missing migrations

### Unit and Integration Tests
```bash
uv run python manage.py compilemessages
uv run pytest -m "not e2e" --cov --cov-report=term-missing
```
EXPECT: all pass, coverage at least 80%

### Browser Validation
```bash
uv run pytest -m e2e
```
EXPECT: the first-run path passes

### Deployment Validation
```bash
KH_HTTPS=true KH_SECRET_KEY=... KH_ALLOWED_HOSTS=example.org uv run python manage.py check --deploy
docker compose config && docker compose build
scripts/smoke_test.sh
scripts/restore_rehearsal.sh
```
EXPECT: no deploy warnings except those documented; both scripts exit 0

### Manual Validation
- [ ] On a clean VM, follow `docs/deployment.md` only: running instance, starter catalog loaded from the private repository (real token, not a mock)
- [ ] Sign in as the seeded admin, change the password, invite a second account, switch the interface to French
- [ ] Restore a backup onto a second VM
- [ ] Confirm two households cannot see each other's pages

---

## Acceptance Criteria
- [ ] All 30 tasks completed (28 numbered tasks plus 5a and 5b)
- [ ] All validation commands pass
- [ ] PRD success signals met: clean-VM deployment with the starter catalog loaded; backup restored onto a second VM; two households isolated; FR/EN switch works
- [ ] Coverage at least 80%, no ruff or bandit findings, no missing migrations
- [ ] Code review and security review done, no open CRITICAL or HIGH findings

## Completion Checklist
- [ ] Code follows the conventions in "Patterns to Mirror"
- [ ] No `print()`, no hardcoded secrets, no secrets in logs
- [ ] Every function signature is annotated and mypy passes; files under 800 lines; CI is green on the branch
- [ ] Translations present for every user-facing string in English and French
- [ ] Docs updated and every documented command was run
- [ ] No scope additions beyond "NOT Building"

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Phase is too large for one pass | H | M | Six checkpoints, each committed and working |
| SQLite shared by two containers misbehaves on some hosts | M | H | Local named volume only, backup API, restore rehearsal script, documented Postgres path through `KH_DATABASE_URL` |
| GitHub private fetch untested against a real repository | M | M | Mocked tests plus the manual check; failure never blocks startup; admin can upload the CSV |
| No Docker daemon in the build sandbox | M | M | Run Docker validations on a real VM; unit tests don't need it |
| Gettext tools missing locally | M | L | Install `gettext`; Docker build installs it |
| mypy and the Django stubs slow progress or report false errors | M | L | Strict mode only on service and domain modules; fall back to pyright if the plugin is troublesome |
| The CI workflow pulls in third-party actions | L | M | Pin actions to full commit SHAs, read-only token permissions, no secrets used |
| Email delivery from a VM fails | M | M | Admin-generated reset link, documented SMTP relay |
| Admins can read all households | H | M | Stated in the docs and sign-up notice; few admins |
| Invitation links leak | M | M | 24-hour expiry, single use, hashed storage, moderators can remove members |

## Notes
- **Stack decision (made here, as the PRD asked)**: Python 3.13, Django 5.2 LTS, SQLite in WAL mode with `KH_DATABASE_URL` as the escape to Postgres, server-rendered templates with a small CSS file, gunicorn, whitenoise, Docker Compose. Reasons: Django ships authentication, password reset, translations, an admin site (which covers "admins see and do everything" almost for free), migrations and CSV tooling; SQLite keeps deployment to one volume and backup to one file; an LTS release means little upgrade work for friends hosting it. Confirmed by the requester after a comparison with Rails, Laravel, TypeScript, FastAPI and PocketBase. Because the goal is the best results from coding agents, a type checker (mypy), a CI workflow and written conventions were added at the same time (Tasks 5a and 5b).
- **Confirmed by the requester**: self-service sign-up only through an invitation link (admins can still create accounts in the admin site); invitation links are single use; a blocked user keeps their memberships; the login identifier is the email address; the private catalog repository holds all six catalog files (`ingredients.csv`, `tools.csv`, `recipes.csv`, `recipe_ingredients.csv`, `recipe_steps.csv`, `recipe_tools.csv`) at a configurable path. The technology stack (Django 5.2 LTS) is confirmed.
- **Recipes** (`recipes.csv`, `recipe_ingredients.csv`, `recipe_steps.csv`, `recipe_tools.csv`) live in the same private repository but are not loaded in this phase, because the recipe models arrive in Phase 3; the seeding registry is written so Phase 3 adds them after ingredients and tools.
- **Evidence limits**: the plan comes from the PRD, project rules and three web searches; no code could be run against real GitHub or a Docker daemon during planning.
