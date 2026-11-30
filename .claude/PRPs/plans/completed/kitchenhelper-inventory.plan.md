# Plan: Inventory (Phase 2)

## Summary
A household records what it has: ingredient stock in the three measure types (weight or volume, whole items, levels), custom "other / not in catalog" items, prepared and bought dishes as portions, each line with a location and an expiry date. Adding stock ("shopped") is pre-filled from the ingredient's defaults and confirmed in one tap. The household also keeps its tool list. A stock view sorted by expiry makes expiring items stand out, and every used, moved and discarded item is logged.

## User Story
As a member of a household, I want to record what is in my kitchen and when it expires, in a tap or two, so that less food is thrown away and the app's inventory matches reality.

## Problem → Solution
No stock exists in the app (households only have members) → a new `inventory` app holds stock lines, a change log, the household's tools and its custom items, with defaults that make entry quick.

## Metadata
- **Complexity**: Large (a new app, 5 models, about 35 files, about 1,800 lines with tests)
- **Source PRD**: `.claude/PRPs/prds/kitchenhelper.prd.md`
- **PRD Phase**: 2 — Inventory (runs with Phase 3; depends on Phase 1, which is complete)
- **Estimated Files**: 36 (18 source, 6 templates and partials, 12 test files)

---

## Decisions and assumptions made in this plan

The PRD fixes most of Phase 2. Where it left a question open, this plan takes the PRD's own proposal. Change any of these before implementing if you disagree.

| # | Decision | Source |
|---|---|---|
| D1 | A custom "other / not in catalog" item has one name and a measure type chosen from the same four types as the catalog (weight, volume, count, level); the unit follows from the type. Admins fix the name and conversion at merge time (Phase 8). | PRD open question, proposal |
| D2 | Level steps stay as built in Phase 1: full, a lot left, a bit left, almost empty, out. | `catalog/measures.py`, PRD proposal |
| D3 | Stock is a set of lines (lots). Each purchase is its own line with its own location and expiry. Using stock takes from the line that expires first. | PRD: "stock is one model of lines" |
| D4 | A weight, volume or count line that reaches zero is deleted (and logged). A level line stays at "out", because Phase 5 reads it as "needs buying". | New |
| D5 | "Used" for an ingredient is a manual entry pre-filled with the whole line (one tap for "used it all"); level items step down one level. Recipe-driven subtraction comes in Phase 4. | PRD "Consumed" |
| D6 | "Expiring soon" means within 3 days, a constant in `inventory/defaults.py`. | New, easy to change |
| D7 | Search by name is accent- and case-insensitive over both languages, done in Python over the (small) catalog because SQLite has no `unaccent`. | New |
| D8 | The household gets a section tab bar (Stock, Tools, Members), at the bottom on phones. Phases 3 to 5 add Recipes, Plan and Groceries tabs. | Agreed in the UX review |
| D9 | The household list card now opens the Stock page; the old "Members and invites" page stays at its address. | New |
| D10 | Every shopped entry records whether the default was accepted unchanged, so the PRD success metric can be measured. | PRD success metrics |
| D11 | Prepared dishes created by cooking arrive in Phase 4. In Phase 2 only bought or hand-entered dishes exist, but the model (`kind = dish`) is ready. | PRD phase scope |

---

## UX Design

### Before
```
Household page: members list, invite button, leave. Nothing about food.
```

### After
```
┌ Stock ────────────────────────────┐   ┌ Add to stock ─────────────────┐
│ [Fridge][Freezer][Cellar][Pantry] │   │ [ search: far…        ]       │
│ ⚠ Milk          1 l   expires in 1│   │  Wheat flour   (pantry)       │
│ ⚠ Yogurt        4     expires in 2│   │  Farfalle      (pantry)       │
│   Chicken     600 g   in 5 days   │   │  + Add something else (custom)│
│   Flour      1 kg    in 340 days  │   │  + A dish (bought or cooked)  │
│   Salt      a bit left            │   └───────────────────────────────┘
│ [Used] [Move] [Discard] per line  │   ┌ Wheat flour ──────────────────┐
│ [+ Add]                           │   │ Amount [1000] g               │
├───────────────────────────────────┤   │ Where  [Pantry ▾]             │
│ Stock | Tools | Members           │   │ Expires [2027-11-30]          │
└───────────────────────────────────┘   │ [ Add to stock ]  ← one tap   │
                                        └───────────────────────────────┘
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Household list card | Opens members page | Opens Stock | D9 |
| Household pages | No section navigation | Tab bar: Stock, Tools, Members | D8 |
| Add stock | none | Search, then a pre-filled form, one tap to save | Defaults from the catalog |
| Expiry | none | Chips: "expired", "soon" (3 days), sorted soonest first | |
| Discard | none | Reason (expired, spoiled, not wanted, other), logged | History page lists it |
| Tools | none | Tick the tools you own; add custom tools | Required later by recipes and grocery lists |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `catalog/measures.py` | 1-100 | `Quantity`, `MeasureType`, `UNIT_FOR`, `StorageLocation`, `Level`, `step_down`: reuse, do not reinvent |
| P0 | `catalog/models.py` | 17-100 | `Ingredient` fields the defaults come from (`default_location`, `default_shelf_life_days`, `default_pack_size`, `always_available`), `display_name`, `name_for` |
| P0 | `households/mixins.py` | 1-40 | `HouseholdMemberRequiredMixin`: every page uses it |
| P0 | `households/services.py` | 34-135 | Service pattern: keyword-only args, `actor`, `transaction.atomic`, `DomainError` |
| P0 | `docs/development.md` | all | Conventions (tests first, files under 800 lines, annotate everything, no secrets in logs) |
| P1 | `households/views.py` | 69-165 | View pattern: thin views, `messages.error(str(error))`, confirm pages, `never_cache` |
| P1 | `households/forms.py` | 1-40 | Form style, `gettext_lazy` labels |
| P1 | `tests/households/test_views.py` | 1-60 | Fixtures (`ana`, `marc`, `two_households`), isolation tests |
| P1 | `tests/conftest.py` | 34-68 | `make_user`, `make_admin` |
| P1 | `core/static/core/app.css` | all | Design tokens and classes to reuse (`.card`, `.card-link`, `.badge`, `.actions`, `.empty-state`) |
| P2 | `households/templates/households/detail.html` | all | Template conventions |
| P2 | `tests/e2e/test_first_run.py` | all | Browser journey to extend |
| P2 | `locale/fr/LC_MESSAGES/django.po` and the helper `fill_po.py` described in `docs/development.md` | - | French strings |

## External Documentation
No external research needed — the feature uses established internal patterns and standard Django. Two Django points to honour: `DecimalField(localize=True)` in forms so French users can type `1,5`; `UniqueConstraint(Lower("name"), "household", ...)` for case-insensitive names (supported on SQLite).

---

## Patterns to Mirror

### NAMING_CONVENTION
```python
# SOURCE: households/services.py:86-94
@transaction.atomic
def create_household(*, creator: User, name: str) -> Household:
    """Create a household; its creator is its first moderator."""
```
Snake_case functions with keyword-only arguments, PascalCase models, one app per domain, `services.py` for rules.

### ERROR_HANDLING
```python
# SOURCE: households/errors.py:1-12, core/errors.py:1-5
class HouseholdError(DomainError):
    """Base class for household rule violations."""

class PermissionDeniedError(HouseholdError):
    """The person is not allowed to do this in this household."""
```
```python
# SOURCE: households/views.py:121-133 (MemberActionView.post)
try:
    service(actor=_user(request), household=self.household, target=membership.user)
except PermissionDeniedError as error:
    raise PermissionDenied from error
except DomainError as error:
    messages.error(request, str(error))
else:
    messages.success(request, success % {"name": membership.user.display_name})
```

### LOGGING_PATTERN
```python
# SOURCE: households/services.py:93
logger.info("household created", extra={"household_id": str(household.pk)})
```
Log ids, never names of food or people's free text, and never tokens.

### SERVICE_PATTERN
```python
# SOURCE: households/services.py:107-113
@transaction.atomic
def remove_member(*, actor: User, household: Household, target: User) -> None:
    """Remove a member from the household (moderators and admins only)."""
    require_can_manage(actor=actor, household=household)
    membership = _require_member(household=household, target=target)
    _ensure_not_last_moderator(membership)
    membership.delete()
```

### VALUE_OBJECT
```python
# SOURCE: catalog/measures.py:73-95
@dataclass(frozen=True)
class Quantity:
    measure_type: MeasureType
    amount: Decimal | None = None
    level: Level | None = None
    def __post_init__(self) -> None: ...  # validates; raises ValueError
```

### HOUSEHOLD_VIEW
```python
# SOURCE: households/views.py:69-83
class HouseholdDetailView(HouseholdMemberRequiredMixin, TemplateView):
    template_name = "households/detail.html"
    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.update(household=self.household, membership=self.membership, ...)
        return context
```

### MODEL_STYLE
```python
# SOURCE: households/models.py:22-37 and catalog/models.py:42-72
id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)   # households
name = models.CharField(_("name"), max_length=100)                            # lazy labels
class Meta: constraints = [models.CheckConstraint(condition=~models.Q(name_en=""), name="...")]
```
`CheckConstraint(condition=...)` (Django 5.1+ spelling), `gettext_lazy` labels, `Meta.ordering`.

### TEST_STRUCTURE
```python
# SOURCE: tests/households/test_views.py:13-45
pytestmark = [pytest.mark.integration, pytest.mark.django_db]

@pytest.fixture
def two_households(ana: Any, marc: Any) -> tuple[Any, Any]:
    return (services.create_household(creator=ana, name="Casa Dupont"), ...)

def test_a_member_cannot_open_another_household_and_gets_a_404(...): ...
```
Descriptive sentence-style test names, Arrange/Act/Assert, `client.force_login`, isolation test for every household page.

### TEMPLATE_STYLE
```django
{# SOURCE: households/templates/households/list.html #}
{% extends "base.html" %}{% load i18n %}
{% block title %}{% trans "Households" %} · KitchenHelper{% endblock %}
{% block content %}<h1>…</h1><a class="card card-link" href="…">…</a>{% endblock %}
```

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `inventory/__init__.py`, `apps.py` | CREATE | New app |
| `inventory/models.py` | CREATE | `CustomIngredient`, `StockItem`, `StockEvent`, `KnownDish`, `OwnedTool` |
| `inventory/migrations/0001_initial.py` | CREATE | Generated |
| `inventory/errors.py` | CREATE | `InventoryError` and subclasses |
| `inventory/defaults.py` | CREATE | Pure: suggestions, expiry status, amount formatting |
| `inventory/search.py` | CREATE | Pure: accent-insensitive ingredient search |
| `inventory/services.py` | CREATE | Stock rules: add, edit, use, move, discard, dishes, custom items |
| `inventory/tools.py` | CREATE | Household tool rules |
| `inventory/forms.py` | CREATE | Stock, custom item, dish, discard, move forms |
| `inventory/views.py`, `inventory/tool_views.py` | CREATE | Stock pages; tool pages (kept apart to stay small) |
| `inventory/urls.py` | CREATE | Under `h/<uuid:household_id>/` |
| `inventory/admin.py` | CREATE | See everything in the admin site |
| `inventory/templates/inventory/*.html` | CREATE | stock, add_search, add_form, custom_form, dish_form, edit, use, move, discard, history, tools |
| `households/templates/households/_tabs.html` | CREATE | Section tab bar |
| `households/services.py` | UPDATE | `require_member_or_admin` |
| `households/templates/households/list.html`, `detail.html` | UPDATE | Card links to Stock; tabs |
| `core/templates/base.html` | UPDATE | `{% block tabs %}` outside `<main>` |
| `core/static/core/app.css` | UPDATE | Tab bar, expiry chips, stock rows |
| `kitchenhelper/settings.py`, `kitchenhelper/urls.py` | UPDATE | Install and route the app |
| `pyproject.toml` | UPDATE | Coverage source, strict mypy overrides for `inventory.*` |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | French strings |
| `docs/development.md`, README | UPDATE | New app in the layout |
| `tests/inventory/…` (12 files), `tests/households/test_views.py`, `tests/e2e/test_first_run.py` | CREATE / UPDATE | Tests first |

## NOT Building
- Recipe-driven consumption, prepared dishes produced by cooking, planned reuse (Phases 4 and 6).
- Grocery lists, "needs buying" lists, restock thresholds (Phase 5). Level lines at "out" are only stored.
- Importing or exporting inventory, barcode scanning, photos (Phase 7).
- Household measures (tablespoon, yogurt pot) and unit conversion (later).
- Merging custom items into the catalog (Phase 8). The household can use a custom item forever until then.
- Per-household default shelf lives, automatic freezing rules, notifications or e-mails about expiry.
- Quantity history charts or waste statistics beyond the plain history list.

---

## Step-by-Step Tasks

Checkpoints: A (tasks 1–5, pure code), B (6–9, rules), C (10–15, stock pages), D (16–19, dishes, custom items, history), E (20–21, tools), F (22–23, navigation), G (24–27, admin, French, docs, browser test, review). Commit and push after each checkpoint with `./scripts/checks.sh` green. Every task: write the test first, watch it fail.

### Task 1: App skeleton
- **ACTION**: Create the `inventory` app and register it.
- **IMPLEMENT**: `inventory/__init__.py`, `apps.py` (`InventoryConfig`, name `inventory`, `BigAutoField`); add `"inventory"` to `INSTALLED_APPS` after `households`; add `path("", include("inventory.urls"))` in `kitchenhelper/urls.py`; add `inventory` to coverage `source` and `inventory.*` to the strict mypy override list in `pyproject.toml`; empty `inventory/urls.py` with `app_name = "inventory"`; empty `tests/inventory/__init__.py`.
- **MIRROR**: `households/apps.py`, `households/urls.py`.
- **GOTCHA**: The app must come after `households` and `catalog` in `INSTALLED_APPS` only for readability; foreign keys are resolved lazily. `core` stays first.
- **VALIDATE**: `./scripts/checks.sh` still passes.

### Task 2: Errors and quantity display (pure)
- **ACTION**: Add `inventory/errors.py` and the display helpers in `inventory/defaults.py`.
- **IMPLEMENT**: Errors: `InventoryError(DomainError)`, `InvalidQuantityError`, `NotEnoughStockError`, `AlwaysAvailableError`, `DuplicateNameError`, `ItemNotFoundError`. In `defaults.py`: `format_quantity(measure_type, amount, level) -> str` (g shown as kg from 1000, ml as l from 1000, count with `ngettext` "piece"/"pieces", level through translated labels in `LEVEL_LABELS`); `expiry_status(expiry, today, soon_days=EXPIRING_SOON_DAYS) -> ExpiryStatus` (frozen dataclass: `state` in `expired|soon|ok|none`, `days` signed); `EXPIRING_SOON_DAYS = 3`.
- **MIRROR**: `catalog/measures.py` (frozen dataclasses, StrEnum), `households/errors.py`.
- **IMPORTS**: `decimal.Decimal`, `datetime.date`, `django.utils.translation.gettext_lazy/ngettext`, `catalog.measures`.
- **GOTCHA**: Display only: stored values stay in g, ml, items. `Decimal` formatting must drop trailing zeros (`1.500` → `1.5`) and use the active locale's decimal comma through `django.utils.formats.number_format`.
- **VALIDATE**: `tests/inventory/test_defaults.py` (written first): `1500 g → "1.5 kg"`, `250 ml`, `2 pieces`/`1 piece`, every level has a label in English and French, expiry states for expired, today, tomorrow, 3 days, 4 days, no date.

### Task 3: Suggestions (pure)
- **ACTION**: Pure function producing the pre-filled "shopped" values.
- **IMPLEMENT**: `Suggestion` frozen dataclass (`amount: Decimal | None`, `level: Level | None`, `location: StorageLocation`, `expiry: date | None`). `suggest_shopped(*, measure_type, default_location, default_shelf_life_days, default_pack_size, today) -> Suggestion`: weight/volume use the pack size (blank if none), count uses the pack size or 1, level uses `Level.FULL`; expiry is `today + shelf life` if set. Also `suggest_dish(today) -> Suggestion` (1 portion, fridge, no expiry).
- **MIRROR**: `catalog/measures.py`.
- **GOTCHA**: The function takes plain values so both `Ingredient` and `CustomIngredient` can use it; do not import models here.
- **VALIDATE**: `tests/inventory/test_suggestions.py`: pack size, no pack size, count default, level full, shelf life adds days, none gives no date, leap-year and month-end dates.

### Task 4: Search (pure)
- **ACTION**: Accent- and case-insensitive search over catalog and custom ingredients.
- **IMPLEMENT**: `normalize(text) -> str` (NFKD, drop combining marks, `casefold`, collapse spaces); `Choice` frozen dataclass (`kind: Literal["catalog","custom"]`, `ref: str`, `label: str`, `hint: str`); `search_choices(*, query, language, catalog, custom, limit=20) -> list[Choice]` ranks names that start with the query first, then ones that contain it, then alphabetical; matches either language's name; skips `always_available` catalog items; an empty query returns the household's custom items only.
- **MIRROR**: `core/i18n.py` (`pick_name`).
- **GOTCHA**: The catalog is small (about 120 rows), so load it once per request and filter in Python (D7). Do not match on `key`.
- **VALIDATE**: `tests/inventory/test_search.py`: `ble` finds `Blé`/`Farine de blé`, `FAR` finds "Farfalle" before "Wheat flour" (contains), English and French names both match, water is never offered, limit respected, empty query.

### Task 5: Models and migration
- **ACTION**: Create the five models.
- **IMPLEMENT**:
  - `CustomIngredient(household FK CASCADE, name 120, measure_type, unit, default_location default pantry, default_shelf_life_days null, created_at)`; `UniqueConstraint(Lower("name"), "household", name=...)`; `clean()` forces `unit = UNIT_FOR[measure_type]`.
  - `StockItem(household FK CASCADE, kind {ingredient, dish}, ingredient FK catalog.Ingredient PROTECT null, custom_ingredient FK PROTECT null, name 120 blank (dishes), amount Decimal(10,3) null, level null, location, expiry_date null, note 200 blank, created_at, updated_at)`; `CheckConstraint`s: ingredient kind has exactly one of the two ingredient FKs and no name; dish kind has a name and no ingredient and an amount; `amount >= 0`; level only with level lines. Properties: `ingredient_ref`, `display_name`, `measure_type`.
  - `StockEvent(household FK CASCADE, item FK StockItem SET_NULL null, kind {shopped, used, moved, edited, discarded}, item_name 160, unit 10, amount Decimal null, level blank, reason {expired, spoiled, not_wanted, other} blank, accepted_default bool null, actor FK SET_NULL null, created_at)`; `Meta.ordering = ["-created_at"]`.
  - `KnownDish(household FK CASCADE, name, last_used)` with the case-insensitive unique constraint.
  - `OwnedTool(household FK CASCADE, tool FK catalog.Tool PROTECT null, custom_name blank, created_at)`; exactly one of `tool` or `custom_name`; unique `(household, tool)` and case-insensitive `(household, custom_name)`.
- **MIRROR**: `households/models.py`, `catalog/models.py` (`CheckConstraint(condition=...)`, `gettext_lazy`, `Meta.ordering`).
- **GOTCHA**: `PROTECT` stops an admin deleting a catalog ingredient that is in stock; the admin site shows Django's standard "cannot delete" page. Run `makemigrations`, commit the migration, and check `makemigrations --check` in `scripts/checks.sh`. Add an index on `(household, expiry_date)` for the expiry-sorted list.
- **VALIDATE**: `tests/inventory/test_models.py` (first): each constraint rejects its bad case (`IntegrityError`), unique names ignore case, `clean()` sets the unit, deleting a household removes its stock, `PROTECT` blocks catalog deletion.

**Checkpoint A**: checks green, commit `feat: add the inventory app with models and pure helpers`, push.

### Task 6: Access rule
- **ACTION**: One shared permission check.
- **IMPLEMENT**: `households/services.py::require_member_or_admin(*, actor, household)` raises `PermissionDeniedError("You are not a member of this household.")` unless the actor is a member or an admin.
- **MIRROR**: `require_can_manage` (services.py:54-56).
- **VALIDATE**: `tests/households/test_services.py` additions: member ok, admin ok, outsider refused.

### Task 7: Stock services — add and edit
- **ACTION**: Rules for putting stock in.
- **IMPLEMENT** (`inventory/services.py`, all `@transaction.atomic`, keyword-only, `actor` first): `add_stock(actor, household, ingredient: Ingredient | CustomIngredient, quantity: Quantity, location, expiry_date, accepted_default) -> StockItem` (refuses `always_available`; checks the measure type matches the ingredient; refuses a negative or zero amount; logs a `shopped` event); `add_dish(actor, household, name, portions, location, expiry_date) -> StockItem` (also upserts `KnownDish`); `edit_stock(actor, item, quantity, location, expiry_date, note)` (logs `edited`); `create_custom_ingredient(actor, household, name, measure_type, default_location, shelf_life) -> CustomIngredient` (duplicate name ignoring case raises `DuplicateNameError`).
- **MIRROR**: `create_household` and `remove_member` (SERVICE_PATTERN, LOGGING_PATTERN).
- **IMPORTS**: `catalog.measures.Quantity`, `inventory.defaults`, `households.services.require_member_or_admin`.
- **GOTCHA**: Validate through `Quantity(...)` and convert its `ValueError` to `InvalidQuantityError` with a user-safe message. `accepted_default` is computed by the view by comparing the submitted values with the suggestion, passed in as a boolean; the service only stores it. Log ids only.
- **VALIDATE**: `tests/inventory/test_services_add.py`: adds each measure type, level line, count default, always-available refused, wrong-type amount refused, zero and negative refused, three decimals max, outsider refused, event written, custom duplicate refused.

### Task 8: Stock services — use, move, discard
- **ACTION**: Rules for taking stock out.
- **IMPLEMENT**: `use_stock(actor, item, amount: Decimal | None, level_step: bool)`: amount items subtract (equal to the remainder or `None` means "all": delete the line, log `used`); more than available raises `NotEnoughStockError`; level items step down one level (`step_down`), the line stays at "out" (D4). `use_ingredient(actor, household, ingredient_ref, amount)` takes from the earliest-expiring lines first (no date last) across lines of the same ingredient. `move_stock(actor, item, location, expiry_date, portions: Decimal | None)`: moving part of a line splits it into two lines (new line gets the new location and expiry); moving all changes the line; logs `moved`. `discard_stock(actor, item, reason)` deletes the line and logs `discarded` with the remaining quantity and reason.
- **MIRROR**: SERVICE_PATTERN, `select_for_update` inside `transaction.atomic` (SQLite runs `IMMEDIATE`, set in Phase 1).
- **GOTCHA**: Events must snapshot name, unit and amount, because the line is deleted; `item` FK is `SET_NULL`. Splitting must not create a zero-amount line. Never change a different household's line: each function checks `item.household_id` against the caller's household first (`ItemNotFoundError`).
- **VALIDATE**: `tests/inventory/test_services_use.py`: partial use, all, over-use refused, level step down to out and stays, earliest-expiry-first across lines, no-date last, split move, full move, discard writes the reason, cross-household item refused, concurrent use of the same line leaves a non-negative amount (two sequential calls on a stale object).

### Task 9: Queries for the stock view
- **ACTION**: One query function for the list.
- **IMPLEMENT**: `stock_for_household(household, location=None) -> list[StockRow]` where `StockRow` is a frozen dataclass (`item`, `label`, `quantity_text`, `expiry: ExpiryStatus`); sorted by expiry ascending with undated lines last, then by name. Use `select_related` for ingredient and custom ingredient. Also `recent_events(household, limit=50)`.
- **GOTCHA**: Avoid N+1: one query for lines with `select_related`, labels from `display_name`. `today` comes from `timezone.localdate()`, passed in for tests.
- **VALIDATE**: `tests/inventory/test_queries.py`: ordering, filter by location, household isolation, query count stays constant with 30 lines (`django_assert_num_queries`).

**Checkpoint B**: checks green, commit `feat: inventory rules for adding, using, moving and discarding stock`, push.

### Task 10: Forms
- **ACTION**: The forms for every entry.
- **IMPLEMENT** (`inventory/forms.py`): `StockEntryForm` (amount `DecimalField(localize=True, min_value=0.001, max_digits=10, decimal_places=3)` required for amount types; level `ChoiceField` for level types; location `ChoiceField` from `StorageLocation`; expiry `DateField` optional with `type="date"` widget); the form is built from a measure type so it shows only the fields that apply; `CustomIngredientForm`, `DishForm`, `UseForm`, `MoveForm`, `DiscardForm` (reason choices), all with `gettext_lazy` labels and `autocomplete="off"` where it matters.
- **MIRROR**: `households/forms.py`.
- **GOTCHA**: `localize=True` so `1,5` works in French; show the unit next to the field label ("Amount (g)"). `inputmode="decimal"` on the widget for phone keyboards. Expiry dates in the past are allowed (stock already expired) but flagged in the list.
- **VALIDATE**: `tests/inventory/test_forms.py`: comma decimals in French, missing amount for weight, level only for level types, bad dates, reason required.

### Task 11: Stock list page
- **ACTION**: The main page.
- **IMPLEMENT**: `StockListView(HouseholdMemberRequiredMixin, TemplateView)` at `h/<uuid>/stock/`, optional `?where=fridge|freezer|cellar|pantry` filter chips; template `stock.html` with rows (name, quantity, location badge, expiry chip: "expired", "soon", days text), quick "Used", "Move", "Discard", "Edit" actions, an Add button, and an empty state. Rows for expired and soon items carry `.expiry-expired`/`.expiry-soon` classes (colour plus text and an icon-free word so colour is not the only signal).
- **MIRROR**: HOUSEHOLD_VIEW, TEMPLATE_STYLE, `list.html` empty state.
- **GOTCHA**: Actions that change data are POST forms or links to confirmation pages; "Discard" goes to a small form page (reason), never a single GET.
- **VALIDATE**: `tests/inventory/test_stock_views.py`: members see their lines sorted by expiry; another household's lines never appear; outsider gets 404; admin can open; filter works; expired and soon chips present in the HTML; empty state.

### Task 12: Add stock — search and pre-filled form
- **ACTION**: The two-step add flow.
- **IMPLEMENT**: `AddSearchView` (`stock/add/`, GET `q`): shows the matches from `search_choices`, links to `add/i/<key>/` and `add/c/<id>/`, plus "Add something not in the list" and "Add a dish". `AddCatalogView` / `AddCustomView` (GET shows the form pre-filled by `suggest_shopped`; POST validates, calls `add_stock` with `accepted_default = submitted == suggestion`, redirects to the list with "Added 1 kg Wheat flour"). The primary button reads "Add to stock" and is the form's default.
- **MIRROR**: `HouseholdCreateView` and `MemberActionView` (messages, redirects).
- **GOTCHA**: The catalog ingredient is looked up by `key`, the custom one by `id` filtered by household (404 otherwise). Always-available ingredients return 404. Keep the page usable on a 320 px screen: one column, large inputs.
- **VALIDATE**: tests: search returns matches in both languages; GET prefilled values equal the suggestion; POST unchanged defaults record `accepted_default=True`; edited values record `False`; custom of another household returns 404; always-available returns 404; invalid input redisplays with errors.

### Task 13: Edit, use, move, discard pages
- **ACTION**: One page each, same layout.
- **IMPLEMENT**: `StockEditView`, `StockUseView` (amount pre-filled with the whole remainder and a "Used it all" button; level items show "One level down"), `StockMoveView` (new location, new expiry by hand, optional portions to split), `StockDiscardView` (reason, default "expired" when the line is past its date, else "spoiled"). All fetch the line with `get_object_or_404(StockItem, pk=..., household=self.household)`.
- **MIRROR**: `MemberActionView` GET confirm, POST act (households/views.py:92-160).
- **GOTCHA**: A line deleted between page load and POST must give a friendly "already gone" message, not a 500: catch `StockItem.DoesNotExist` and `ItemNotFoundError`.
- **VALIDATE**: tests: each GET shows the item and defaults; each POST applies and redirects; other household's line 404; second POST after deletion shows the message.

### Task 14: Expiry styling and amounts in the template layer
- **ACTION**: Template filters and CSS.
- **IMPLEMENT**: `inventory/templatetags/inventory_ui.py` with `quantity_text` and `expiry_text` filters ("in 3 days", "today", "expired 2 days ago" translated with `ngettext`); CSS `.stock-row`, `.chip`, `.expiry-soon`, `.expiry-expired`, the tab bar later.
- **GOTCHA**: Colours come from the existing tokens; extend the contrast test (`TEXT_PAIRS`) with the new chip pairs in both themes before using them.
- **VALIDATE**: `tests/inventory/test_templatetags.py`; the extended contrast tests pass.

### Task 15: Household list opens Stock
- **ACTION**: Change the entry point (D9).
- **IMPLEMENT**: Card links in `households/list.html` use `inventory:stock`; update the matching tests in `tests/households/test_views.py` (`test_every_household_in_the_list_is_one_big_link`).
- **VALIDATE**: updated test passes; nothing else changes.

**Checkpoint C**: checks green, browser journey for add and use (task 26 draft), commit `feat: inventory pages for stock`, push.

### Task 16: Custom ingredients
- **ACTION**: "Add something not in the list".
- **IMPLEMENT**: `CustomIngredientCreateView` at `stock/custom/new/` (name, measured by with plain-language options: "weight (g)", "volume (ml)", "whole items", "by feel (level)", usual place, optional shelf life); on success go straight to `add/c/<id>/`. Duplicate names (any case) show the form error.
- **VALIDATE**: tests: creates and redirects to the add form; duplicate refused; unit follows type; cannot be seen by another household; the search lists it.

### Task 17: Dishes
- **ACTION**: Bought and hand-entered dishes.
- **IMPLEMENT**: `DishAddView` at `stock/dish/new/` (name, portions, where default fridge, expiry optional); a "Dishes you entered before" list of `KnownDish` (most recent first, 10) as buttons that prefill the name; saving updates `KnownDish.last_used`. Dish lines show "portions" in the list.
- **VALIDATE**: tests: add a dish, known dishes listed and prefilled, case-insensitive duplicates reuse one known dish, isolation, dish use/move/discard work through the same pages.

### Task 18: History page
- **ACTION**: Show what happened.
- **IMPLEMENT**: `HistoryView` at `stock/history/` listing the last 50 events (shopped, used, moved, edited, discarded with the reason, who, when). Link from the stock page ("History").
- **VALIDATE**: tests: events appear newest first; another household's events never appear; discards show their reason.

### Task 19: Checkpoint D hardening
- **ACTION**: Review pass of pages 11–18.
- **IMPLEMENT**: run `code-reviewer`, `django-reviewer` and `security-reviewer` agents; fix CRITICAL and HIGH findings; verify every view uses the mixin and filters by household.
- **VALIDATE**: `grep -rn "StockItem.objects" inventory/views.py` shows only household-filtered queries; checks green.

**Checkpoint D**: commit `feat: custom items, dishes and history`, push.

### Task 20: Household tools — rules
- **ACTION**: The tool list.
- **IMPLEMENT** (`inventory/tools.py`): `set_tool_owned(actor, household, tool, owned: bool)` (idempotent), `add_custom_tool(actor, household, name)` (duplicate refused, case-insensitive; names matching a catalog tool name in either language are refused with a hint to use the catalog tool), `remove_custom_tool(actor, household, tool_id)`; `tools_for_household(household) -> list[ToolRow]` (catalog tools with `owned`, then custom tools), names in the active language.
- **MIRROR**: SERVICE_PATTERN.
- **VALIDATE**: `tests/inventory/test_tools.py`: toggle on and off, idempotent, custom add and remove, duplicates, isolation, outsider refused, catalog tools ordered by name.

### Task 21: Household tools — pages
- **ACTION**: `tools/` page with a toggle per tool.
- **IMPLEMENT**: `ToolsView` (list; each row a switch-style button posting to `tools/<key>/toggle/`), custom tool add form, remove button for custom tools; summary "You have 9 of 23 tools".
- **GOTCHA**: 23 rows on a phone: keep rows 48 px, a single column, no JS needed.
- **VALIDATE**: tests: page lists all catalog tools in both languages; toggle works; custom tool add and remove; isolation 404; admin can open.

**Checkpoint E**: commit `feat: household tool list`, push.

### Task 22: Section tab bar
- **ACTION**: Navigation between the household's pages (D8).
- **IMPLEMENT**: `households/templates/households/_tabs.html` (Stock, Tools, Members with `aria-current="page"`), included via a new `{% block tabs %}` in `base.html` placed after `</main>`; CSS: fixed bottom bar below 40 rem, a row under the header on wider screens, `padding-bottom` on `main` so content is never hidden. Household pages set `active_tab`.
- **GOTCHA**: Keep it free of JavaScript; tap targets 48 px; works in dark mode (tokens); the 320 px overflow test must still pass; the skip link still comes first.
- **VALIDATE**: tests: tabs present on stock, tools, members and history pages, absent on the households list; the correct tab is current.

### Task 23: Members page keeps working
- **ACTION**: Make sure nothing regressed.
- **IMPLEMENT**: add `active_tab="members"` to the detail and invite views' context; confirm pages (remove, leave) show no tabs.
- **VALIDATE**: the existing household tests pass unchanged except those updated in tasks 15 and 22.

### Task 24: Admin site
- **ACTION**: Admins see everything.
- **IMPLEMENT**: `inventory/admin.py` registering `StockItem`, `StockEvent` (read-only), `CustomIngredient`, `OwnedTool`, `KnownDish` with search, filters by household and kind, `list_select_related`.
- **MIRROR**: `households/admin.py`.
- **VALIDATE**: `tests/inventory/test_admin.py`: admin can open each changelist; events cannot be edited or added.

### Task 25: French and docs
- **ACTION**: Translate and document.
- **IMPLEMENT**: `makemessages` then add every new string to the French dictionary and run the fill script (no fuzzy entries); add `inventory` to the layout list in `docs/development.md` and a short "Inventory" section (lines model, level rule, defaults, how to add a stock operation); README feature list.
- **VALIDATE**: no empty `msgstr`; `compilemessages` clean; a test renders the stock page in French and checks "Ajouter au stock".

### Task 26: Browser journey
- **ACTION**: Extend the Playwright test.
- **IMPLEMENT**: In `tests/e2e/test_first_run.py` (or a new file if it would pass 200 lines): create a household, add "Wheat flour" from the search with one tap, add a level item, mark one used, discard another with a reason, confirm the stock page and history page, toggle a tool; check no horizontal scroll at 320 px on the stock, add and tools pages; both themes are covered by the contrast test.
- **VALIDATE**: `uv run pytest -m e2e` passes.

### Task 27: Full validation and review
- **ACTION**: Close the phase.
- **IMPLEMENT**: run every validation command below; code and security review agents on the full diff; fix findings; write `.claude/PRPs/reports/kitchenhelper-inventory-report.md`; update the PRD (Phase 2 complete, decisions log); archive this plan under `plans/completed/`.

---

## Testing Strategy

### Unit Tests (pure code, no database)
| Test | Input | Expected | Edge case? |
|---|---|---|---|
| format weight | 1500 g | "1.5 kg" (French "1,5 kg") | |
| format count | 1 / 2 items | "1 piece" / "2 pieces" | plural |
| expiry today | expiry = today | `soon`, 0 days | boundary |
| expiry 3 / 4 days | | `soon` / `ok` | boundary |
| suggestion without pack size | weight, no pack | amount blank | yes |
| suggestion level | level | full | |
| search accents | "ble" | finds "Blé" | yes |
| search water | "water" | not offered | yes |

### Integration Tests (services, views)
| Test | Expected | Edge case? |
|---|---|---|
| add each measure type | line + `shopped` event | |
| zero / negative / 4 decimals | refused with a clear message | yes |
| wrong measure type for amount | refused | yes |
| use more than available | `NotEnoughStockError`, nothing changed | yes |
| use across lines | earliest expiry first | yes |
| level at out | stays, can be set higher by editing | yes |
| move part | two lines, totals equal | yes |
| discard | line gone, event with reason | |
| other household's line | 404 / `ItemNotFoundError` | security |
| outsider | 404; admin allowed | security |
| French input "1,5" | accepted | yes |
| query count | constant with 30 lines | performance |

### Edge Cases Checklist
- [ ] Empty stock (empty state), empty search, no matches
- [ ] Maximum size: amount 9999999.999; name 120 characters
- [ ] Invalid types: letters in amount, impossible date
- [ ] Concurrent use of the same line (second action sees the changed amount)
- [ ] Always-available ingredients never in stock
- [ ] Line deleted between page load and submit
- [ ] Permission denied for outsiders and for blocked users (cannot sign in)
- [ ] Both languages and both themes; 320 px width

---

## Validation Commands

### Static Analysis
```bash
./scripts/checks.sh
```
EXPECT: ruff, ruff format, mypy (strict on `inventory.*`), bandit, `manage.py check`, `makemigrations --check`, `compilemessages` all clean.

### Unit and integration tests
```bash
uv run pytest -m "not e2e" tests/inventory tests/households
```
EXPECT: all pass.

### Full Test Suite
```bash
./scripts/checks.sh   # includes the whole suite with the 80% coverage gate
```
EXPECT: no regressions; coverage stays at or above 80% (target 90%+ for `inventory`).

### Database Validation
```bash
KH_SECRET_KEY=$(python3 -c "print('d'*60)") KH_ALLOWED_HOSTS=localhost uv run python manage.py makemigrations --check --dry-run
```
EXPECT: no changes detected.

### Browser Validation
```bash
uv run pytest -m e2e
```
EXPECT: the extended journey passes, no horizontal scroll at 320 px.

### Manual Validation (on a Preview server, on a phone)
- [ ] Add flour from the search in two taps; the date and amount were already filled in
- [ ] Add a level item (salt) and step it down
- [ ] Add a bought dish, move it to the freezer with a new date, then discard it with a reason
- [ ] Expired and soon items stand out and sort first
- [ ] Two households cannot see each other's stock
- [ ] Switch to French; tick tools; the tab bar stays reachable in dark mode

---

## Acceptance Criteria
- [ ] All 27 tasks completed
- [ ] All validation commands pass
- [ ] Tests written first and passing; coverage at or above 80%
- [ ] No type errors, no lint errors, no bandit findings
- [ ] PRD success signal met: entries confirm in one tap; expiring items stand out
- [ ] Household isolation proven for every new page

## Completion Checklist
- [ ] Code follows discovered patterns (services, mixin, thin views)
- [ ] Domain errors carry user-safe messages; logs hold ids only
- [ ] Tests follow the fixture and naming style
- [ ] No hardcoded values: thresholds and limits are named constants
- [ ] Documentation and French strings updated
- [ ] Files stay under 800 lines
- [ ] No scope additions beyond "NOT Building"

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Entry is still too much work, so inventory goes stale | Medium | High | One-tap adds from defaults, `accepted_default` metric, quick Used and Discard actions; review after the friends try it |
| Level items and amount items confuse users | Medium | Medium | Plain labels, level stays visible at "out", examples in the add form |
| Accent-insensitive search on a growing catalog | Low | Low | Python filter is fine for hundreds of rows; revisit with a search column in Phase 8 |
| Decimal input in French | Medium | Medium | `localize=True` plus tests with "1,5" |
| Stock deleted while another page is open | Medium | Low | Friendly "already gone" handling (task 13) |
| `PROTECT` blocks admins deleting used catalog items | Low | Low | Intended; admin sees Django's standard message; Phase 8 adds merging |
| Tab bar covers content on small phones | Medium | Medium | Bottom padding, the 320 px browser check |

## Notes
- Confidence for single-pass implementation: 8/10. The pieces reuse patterns from Phase 1; the least certain parts are the splitting and earliest-expiry-first rules (covered by tests) and the French decimal handling.
- Phase 3 (Recipes) can run in parallel: it shares only the catalog, and the two phases touch different apps. The tab bar is the one shared file (`_tabs.html`); Phase 3 adds a tab.
- Open questions from the PRD that remain open and do not block this phase: MVP numeric targets, how users are told admins see everything, optional tools on grocery lists, plan slot types, household measures per ingredient, "keeps" defaults.
