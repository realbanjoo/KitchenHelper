"""Cooking an item: the pre-filled suggestion, and the one transaction that applies what the cook
agreed to.

Nothing changes stock until the cook confirms. On confirming, the ingredients used leave stock
(earliest-expiring lines first), other stock lines are used, level ingredients step down only if
the cook ticked them, prepared portions are stored with their recipe, and the item is done.
Short stock never blocks: what exists is taken and the rest is reported.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import MeasureType, StorageLocation
from catalog.models import Ingredient
from households.models import Household
from inventory import removal
from inventory.consume import add_prepared, consume_ingredient
from inventory.defaults import format_portions, format_quantity
from inventory.errors import AlreadyOutError, ItemNotFoundError
from inventory.models import CustomIngredient, StockItem, StockKind
from inventory.services import check_access, locked_item, stock_filter
from plans.coverage import stock_of
from plans.errors import InvalidEntryError
from plans.models import MAX_PORTIONS, Kind, PlanEntry
from plans.services import finish, planned_entry
from recipes.models import Recipe, RecipeIngredient
from recipes.scaling import scale_amount

logger = logging.getLogger(__name__)

MAX_STORED_ROWS = 3
MAX_EXTRA_LINES = 10
ZERO = Decimal(0)
DEFAULT_PLACE = StorageLocation.FRIDGE.value


# --- The suggestion --------------------------------------------------------------------------


@dataclass(frozen=True)
class LineSuggestion:
    """One recipe ingredient, scaled, with what stock holds (None for level ingredients)."""

    line_id: int
    label: str
    amount: Decimal | None
    unit: str
    measure: MeasureType
    in_stock: Decimal | None

    @property
    def is_level(self) -> bool:
        return self.measure is MeasureType.LEVEL


@dataclass(frozen=True)
class StoredSuggestion:
    portions: int
    location: str
    expiry_date: date | None


@dataclass(frozen=True)
class Suggestion:
    entry: PlanEntry
    recipe: Recipe
    servings: int
    lines: tuple[LineSuggestion, ...]
    stored: StoredSuggestion


def _recipe_of(entry: PlanEntry) -> Recipe:
    if entry.kind not in (Kind.COOK, Kind.PREP):
        raise InvalidEntryError(_("Only a recipe can be cooked."))
    if entry.recipe is None:
        raise InvalidEntryError(
            _("This recipe was removed, so it cannot be cooked. Remove the item from the plan.")
        )
    return entry.recipe


def _item_of(line: RecipeIngredient) -> Ingredient | CustomIngredient | None:
    return line.ingredient or line.custom_ingredient


def _is_always_available(item: Ingredient | CustomIngredient) -> bool:
    return isinstance(item, Ingredient) and item.always_available


def _name_of(item: Ingredient | CustomIngredient) -> str:
    return item.display_name if isinstance(item, Ingredient) else item.name


def _recipe_lines(recipe: Recipe) -> list[RecipeIngredient]:
    found = recipe.ingredients.select_related("ingredient", "custom_ingredient")
    return [line for line in found.order_by("position") if _item_of(line) is not None]


def _scaled(line: RecipeIngredient, recipe: Recipe, servings: int) -> Decimal | None:
    if line.quantity is None:
        return None
    return scale_amount(line.quantity, recipe.servings, servings)


def default_stored(recipe: Recipe, kind: str, servings: int) -> StoredSuggestion:
    """A meal prep stores every portion in the fridge; a plain cook stores none."""
    expiry = None
    if recipe.keeps_days is not None:
        expiry = timezone.localdate() + timedelta(days=recipe.keeps_days)
    return StoredSuggestion(servings if kind == Kind.PREP else 0, DEFAULT_PLACE, expiry)


def cook_suggestion(
    household: Household, entry: PlanEntry, servings: int | None = None
) -> Suggestion:
    """The pre-filled confirmation for an item, for ``servings`` portions (default: planned)."""
    recipe = _recipe_of(entry)
    wanted = servings if servings is not None and 1 <= servings <= MAX_PORTIONS else entry.servings
    stock = stock_of(household)
    lines: list[LineSuggestion] = []
    for line in _recipe_lines(recipe):
        item = _item_of(line)
        if item is None or _is_always_available(item):
            continue
        measure = MeasureType(item.measure_type)
        key = (
            f"i:{line.ingredient_id}"
            if line.ingredient_id is not None
            else f"c:{line.custom_ingredient_id}"
        )
        in_stock = None if measure is MeasureType.LEVEL else stock.amounts.get(key, ZERO)
        amount = None if measure is MeasureType.LEVEL else _scaled(line, recipe, wanted)
        lines.append(LineSuggestion(line.pk, _name_of(item), amount, item.unit, measure, in_stock))
    return Suggestion(
        entry, recipe, wanted, tuple(lines), default_stored(recipe, entry.kind, wanted)
    )


# --- Confirming ------------------------------------------------------------------------------


@dataclass(frozen=True)
class ExtraLine:
    """Another stock line the cook used, and how much."""

    stock_item_id: int
    amount: Decimal


@dataclass(frozen=True)
class StoredPortions:
    """Portions to keep, in one place, with one expiry date."""

    portions: int
    location: str
    expiry_date: date | None


@dataclass(frozen=True)
class CookInput:
    """What the cook agreed to. A line left out or at zero is skipped."""

    servings_cooked: int
    ingredient_amounts: Mapping[int, Decimal | None] = field(default_factory=dict)
    level_steps: frozenset[int] = frozenset()
    extra_lines: tuple[ExtraLine, ...] = ()
    stored: tuple[StoredPortions, ...] = ()


@dataclass(frozen=True)
class ResultLine:
    label: str
    text: str


@dataclass(frozen=True)
class CookResult:
    """What cooking did: ingredients taken, other lines used, portions stored, what was short."""

    taken: tuple[ResultLine, ...]
    extras: tuple[ResultLine, ...]
    stored: tuple[ResultLine, ...]
    missing: tuple[ResultLine, ...]


def _validate(data: CookInput, lines: dict[int, RecipeIngredient]) -> None:
    if not 1 <= data.servings_cooked <= MAX_PORTIONS:
        raise InvalidEntryError(
            _("Portions must be between 1 and %(max)d.") % {"max": MAX_PORTIONS}
        )
    for line_id, amount in data.ingredient_amounts.items():
        if line_id not in lines or (amount is not None and amount < ZERO):
            raise InvalidEntryError(_("One of the amounts cannot be used."))
    levels = {pk for pk, line in lines.items() if _is_level(line)}
    if not data.level_steps <= levels:
        raise InvalidEntryError(_("One of the amounts cannot be used."))
    if len(data.stored) > MAX_STORED_ROWS or len(data.extra_lines) > MAX_EXTRA_LINES:
        raise InvalidEntryError(_("There are too many lines."))
    places = {place.value for place in StorageLocation}
    for row in data.stored:
        if row.portions < 0 or (row.portions > 0 and row.location not in places):
            raise InvalidEntryError(_("Choose where the portions are kept."))
    if any(extra.amount <= ZERO for extra in data.extra_lines):
        raise InvalidEntryError(_("One of the amounts cannot be used."))


def _is_level(line: RecipeIngredient) -> bool:
    item = _item_of(line)
    return item is not None and MeasureType(item.measure_type) is MeasureType.LEVEL


def _step_down_one(actor: User, household: Household, item: Ingredient | CustomIngredient) -> bool:
    """Lower the level of the first line of this ingredient that is not already out.

    Lines are tried earliest expiry first (undated last). False if none can be lowered.
    """
    lines = (
        StockItem.objects.select_for_update(of=("self",))
        .filter(household=household, **stock_filter(item))
        .order_by(F("expiry_date").asc(nulls_last=True), "id")
    )
    for line in lines:
        try:
            removal.use_stock(actor=actor, household=household, item=line, amount=None)
        except AlreadyOutError:
            continue
        return True
    return False


def _use_extra(
    actor: User, household: Household, extra: ExtraLine
) -> tuple[ResultLine | None, ResultLine | None]:
    """Use another stock line, clamped to what it holds. Returns (used, missing)."""
    try:
        line = locked_item(household=household, item=StockItem(pk=extra.stock_item_id))
    except ItemNotFoundError:
        return None, ResultLine(_("An item"), _("is no longer in your stock"))
    name = line.display_name
    if line.amount is None:  # a level: one step down
        try:
            removal.use_stock(actor=actor, household=household, item=line, amount=None)
        except AlreadyOutError:
            return None, ResultLine(name, _("none left"))
        return ResultLine(name, _("one level lower")), None
    held = line.amount
    used = min(extra.amount, held)
    removal.use_stock(
        actor=actor, household=household, item=line, amount=None if used == held else used
    )
    measure = line.measure_type
    is_dish = line.kind == StockKind.DISH

    def show(amount: Decimal) -> str:
        return format_portions(amount) if is_dish else format_quantity(measure, amount, None)

    short = extra.amount - used
    return ResultLine(name, show(used)), ResultLine(name, show(short)) if short > ZERO else None


def _lock_stock(household: Household, lines: dict[int, RecipeIngredient], data: CookInput) -> None:
    """Lock every stock line this cooking may touch in one fixed order (by id).

    Two members cooking at once then wait for each other instead of deadlocking on PostgreSQL.
    """
    wanted = Q(pk__in=[extra.stock_item_id for extra in data.extra_lines])
    ingredient_ids = [line.ingredient_id for line in lines.values() if line.ingredient_id]
    custom_ids = [line.custom_ingredient_id for line in lines.values() if line.custom_ingredient_id]
    wanted |= Q(ingredient_id__in=ingredient_ids) | Q(custom_ingredient_id__in=custom_ids)
    list(
        StockItem.objects.select_for_update(of=("self",))
        .filter(wanted, household=household)
        .order_by("id")
    )


def _use_ingredient(
    actor: User, household: Household, recipe: Recipe, line: RecipeIngredient, data: CookInput
) -> tuple[list[ResultLine], list[ResultLine]]:
    """Take one recipe line from stock as agreed. Returns (taken, missing); never blocks."""
    item = _item_of(line)
    if item is None or _is_always_available(item):
        return [], []
    label = _name_of(item)
    if _is_level(line):
        if line.pk not in data.level_steps:
            return [], []
        if _step_down_one(actor, household, item):
            return [ResultLine(label, _("one level lower"))], []
        return [], [ResultLine(label, _("none left"))]
    amount = data.ingredient_amounts.get(line.pk)
    if amount is None or amount == ZERO:
        return [], []
    consumed = consume_ingredient(
        actor=actor,
        household=household,
        ingredient=item,
        amount=amount,
        accepted_default=amount == _scaled(line, recipe, data.servings_cooked),
    )
    measure = MeasureType(item.measure_type)
    taken = [ResultLine(label, format_quantity(measure, consumed.taken, None))]
    short = [ResultLine(label, format_quantity(measure, consumed.missing, None))]
    return (taken if consumed.taken > ZERO else []), (short if consumed.missing > ZERO else [])


def _store_portions(
    actor: User, household: Household, recipe: Recipe, data: CookInput
) -> list[ResultLine]:
    """Store the prepared portions the cook asked to keep, each with its recipe and expiry."""
    name = recipe.name_for(translation.get_language())
    stored: list[ResultLine] = []
    for row in data.stored:
        if row.portions == 0:
            continue
        add_prepared(
            actor=actor,
            household=household,
            recipe=recipe,
            name=name,
            portions=Decimal(row.portions),
            location=row.location,
            expiry_date=row.expiry_date,
        )
        stored.append(ResultLine(name, format_portions(Decimal(row.portions))))
    return stored


@transaction.atomic
def cook_entry(
    *, actor: User, household: Household, entry: PlanEntry, data: CookInput
) -> CookResult:
    """Apply what the cook agreed to, all or nothing."""
    check_access(actor=actor, household=household)
    current = planned_entry(household, entry)
    recipe = _recipe_of(current)
    lines = {line.pk: line for line in _recipe_lines(recipe)}
    _validate(data, lines)
    _lock_stock(household, lines, data)

    taken: list[ResultLine] = []
    missing: list[ResultLine] = []
    for line in lines.values():
        used, short = _use_ingredient(actor, household, recipe, line, data)
        taken.extend(used)
        missing.extend(short)

    extras: list[ResultLine] = []
    for extra in data.extra_lines:
        used_extra, short_extra = _use_extra(actor, household, extra)
        if used_extra is not None:
            extras.append(used_extra)
        if short_extra is not None:
            missing.append(short_extra)

    stored = _store_portions(actor, household, recipe, data)

    finish(household, current)
    logger.info("item cooked", extra={"household_id": str(household.pk), "entry_id": current.pk})
    return CookResult(tuple(taken), tuple(extras), tuple(stored), tuple(missing))
