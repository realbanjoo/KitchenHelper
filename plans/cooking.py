"""Cooking an item: the pre-filled suggestion, and the one transaction that applies what the cook
agreed to.

Nothing changes stock until the cook confirms. On confirming, the food used leaves stock
(earliest-expiring lines first), other stock lines are used, level foods step down only if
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
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import MeasureType, StorageLocation
from catalog.models import Food
from households.models import Household
from households.services import require_member_or_admin
from inventory import removal
from inventory.consume import add_prepared, consume_food
from inventory.defaults import format_quantity
from inventory.errors import AlreadyOutError, ItemNotFoundError
from inventory.models import StockItem
from inventory.services import locked_item
from plans.coverage import stock_key, stock_of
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
    """One recipe food line, scaled, with what stock holds (None for level foods)."""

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
class OutputSuggestion:
    """What the recipe makes, for the portions cooked, and what to keep of it."""

    food: Food
    made: Decimal  # the whole output, in the food's unit
    keep: Decimal  # the amount pre-filled to store (all of it for a meal prep, none for a cook)
    location: str
    expiry_date: date | None


@dataclass(frozen=True)
class Suggestion:
    entry: PlanEntry
    recipe: Recipe
    servings: int
    lines: tuple[LineSuggestion, ...]
    output: OutputSuggestion


def _recipe_of(entry: PlanEntry) -> Recipe:
    if entry.kind not in (Kind.COOK, Kind.PREP):
        raise InvalidEntryError(_("Only a recipe can be cooked."))
    if entry.recipe is None:
        raise InvalidEntryError(
            _("This recipe was removed, so it cannot be cooked. Remove the item from the plan.")
        )
    return entry.recipe


def _recipe_lines(recipe: Recipe) -> list[RecipeIngredient]:
    found = recipe.ingredients.select_related("food")
    return list(found.order_by("position"))


def _scaled(line: RecipeIngredient, recipe: Recipe, servings: int) -> Decimal | None:
    if line.quantity is None:
        return None
    return scale_amount(line.quantity, recipe.servings, servings)


def default_output(recipe: Recipe, kind: str, servings: int) -> OutputSuggestion:
    """What a recipe makes for ``servings`` portions. A meal prep keeps all of it, a cook none."""
    food = recipe.output_food
    made = scale_amount(recipe.output_amount, recipe.servings, servings)
    days = recipe.keeps_days if recipe.keeps_days is not None else food.default_shelf_life_days
    expiry = timezone.localdate() + timedelta(days=days) if days is not None else None
    keep = made if kind == Kind.PREP else ZERO
    return OutputSuggestion(food, made, keep, food.default_location, expiry)


def cook_suggestion(
    household: Household, entry: PlanEntry, servings: int | None = None
) -> Suggestion:
    """The pre-filled confirmation for an item, for ``servings`` portions (default: planned)."""
    recipe = _recipe_of(entry)
    wanted = servings if servings is not None and 1 <= servings <= MAX_PORTIONS else entry.servings
    stock = stock_of(household)
    lines: list[LineSuggestion] = []
    for line in _recipe_lines(recipe):
        item = line.food
        if item.always_available:
            continue
        measure = MeasureType(item.measure_type)
        key = stock_key(line.food_id)
        in_stock = None if measure is MeasureType.LEVEL else stock.amounts.get(key, ZERO)
        amount = None if measure is MeasureType.LEVEL else _scaled(line, recipe, wanted)
        lines.append(
            LineSuggestion(line.pk, item.display_name, amount, item.unit, measure, in_stock)
        )
    return Suggestion(
        entry, recipe, wanted, tuple(lines), default_output(recipe, entry.kind, wanted)
    )


# --- Confirming ------------------------------------------------------------------------------


@dataclass(frozen=True)
class ExtraLine:
    """Another stock line the cook used, and how much."""

    stock_item_id: int
    amount: Decimal


@dataclass(frozen=True)
class StoredOutput:
    """An amount of the food the recipe made to keep, in one place, with one expiry date."""

    amount: Decimal
    location: str
    expiry_date: date | None


@dataclass(frozen=True)
class CookInput:
    """What the cook agreed to. A line left out or at zero is skipped."""

    servings_cooked: int
    food_amounts: Mapping[int, Decimal | None] = field(default_factory=dict)
    level_steps: frozenset[int] = frozenset()
    extra_lines: tuple[ExtraLine, ...] = ()
    stored: tuple[StoredOutput, ...] = ()


@dataclass(frozen=True)
class ResultLine:
    label: str
    text: str


@dataclass(frozen=True)
class CookResult:
    """What cooking did: food taken, other lines used, food stored, what was short."""

    taken: tuple[ResultLine, ...]
    extras: tuple[ResultLine, ...]
    stored: tuple[ResultLine, ...]
    missing: tuple[ResultLine, ...]


def _validate(data: CookInput, lines: dict[int, RecipeIngredient]) -> None:
    if not 1 <= data.servings_cooked <= MAX_PORTIONS:
        raise InvalidEntryError(
            _("Portions must be between 1 and %(max)d.") % {"max": MAX_PORTIONS}
        )
    for line_id, amount in data.food_amounts.items():
        if line_id not in lines or (amount is not None and amount < ZERO):
            raise InvalidEntryError(_("One of the amounts cannot be used."))
    levels = {pk for pk, line in lines.items() if _is_level(line)}
    if not data.level_steps <= levels:
        raise InvalidEntryError(_("One of the amounts cannot be used."))
    if len(data.stored) > MAX_STORED_ROWS or len(data.extra_lines) > MAX_EXTRA_LINES:
        raise InvalidEntryError(_("There are too many lines."))
    places = {place.value for place in StorageLocation}
    for row in data.stored:
        if row.amount < ZERO or (row.amount > ZERO and row.location not in places):
            raise InvalidEntryError(_("Choose where the food is kept."))
    if any(extra.amount <= ZERO for extra in data.extra_lines):
        raise InvalidEntryError(_("One of the amounts cannot be used."))


def _is_level(line: RecipeIngredient) -> bool:
    return MeasureType(line.food.measure_type) is MeasureType.LEVEL


def _step_down_one(actor: User, household: Household, item: Food) -> bool:
    """Lower the level of the first line of this food that is not already out.

    Lines are tried earliest expiry first (undated last). False if none can be lowered.
    """
    lines = (
        StockItem.objects.select_for_update(of=("self",))
        .filter(household=household, food=item)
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

    def show(amount: Decimal) -> str:
        return format_quantity(measure, amount, None)

    short = extra.amount - used
    return ResultLine(name, show(used)), ResultLine(name, show(short)) if short > ZERO else None


def _lock_stock(household: Household, lines: dict[int, RecipeIngredient], data: CookInput) -> None:
    """Lock every stock line this cooking may touch in one fixed order (by id).

    Two members cooking at once then wait for each other instead of deadlocking on PostgreSQL.
    """
    wanted = Q(pk__in=[extra.stock_item_id for extra in data.extra_lines])
    wanted |= Q(food_id__in=[line.food_id for line in lines.values()])
    list(
        StockItem.objects.select_for_update(of=("self",))
        .filter(wanted, household=household)
        .order_by("id")
    )


def _use_food(
    actor: User, household: Household, recipe: Recipe, line: RecipeIngredient, data: CookInput
) -> tuple[list[ResultLine], list[ResultLine]]:
    """Take one recipe line from stock as agreed. Returns (taken, missing); never blocks."""
    item = line.food
    if item.always_available:
        return [], []
    label = item.display_name
    if _is_level(line):
        if line.pk not in data.level_steps:
            return [], []
        if _step_down_one(actor, household, item):
            return [ResultLine(label, _("one level lower"))], []
        return [], [ResultLine(label, _("none left"))]
    amount = data.food_amounts.get(line.pk)
    if amount is None or amount == ZERO:
        return [], []
    consumed = consume_food(
        actor=actor,
        household=household,
        food=item,
        amount=amount,
        accepted_default=amount == _scaled(line, recipe, data.servings_cooked),
    )
    measure = MeasureType(item.measure_type)
    taken = [ResultLine(label, format_quantity(measure, consumed.taken, None))]
    short = [ResultLine(label, format_quantity(measure, consumed.missing, None))]
    return (taken if consumed.taken > ZERO else []), (short if consumed.missing > ZERO else [])


def _store_output(
    actor: User, household: Household, recipe: Recipe, data: CookInput
) -> list[ResultLine]:
    """Store the amounts of the food the recipe made that the cook asked to keep."""
    food = recipe.output_food
    measure = MeasureType(food.measure_type)
    stored: list[ResultLine] = []
    for row in data.stored:
        if row.amount == ZERO:
            continue
        add_prepared(
            actor=actor,
            household=household,
            recipe=recipe,
            food=food,
            amount=row.amount,
            location=row.location,
            expiry_date=row.expiry_date,
        )
        stored.append(ResultLine(food.display_name, format_quantity(measure, row.amount, None)))
    return stored


@transaction.atomic
def cook_entry(
    *, actor: User, household: Household, entry: PlanEntry, data: CookInput
) -> CookResult:
    """Apply what the cook agreed to, all or nothing."""
    require_member_or_admin(actor=actor, household=household)
    current = planned_entry(household, entry)
    recipe = _recipe_of(current)
    lines = {line.pk: line for line in _recipe_lines(recipe)}
    _validate(data, lines)
    _lock_stock(household, lines, data)

    taken: list[ResultLine] = []
    missing: list[ResultLine] = []
    for line in lines.values():
        used, short = _use_food(actor, household, recipe, line, data)
        taken.extend(used)
        missing.extend(short)

    extras: list[ResultLine] = []
    for extra in data.extra_lines:
        used_extra, short_extra = _use_extra(actor, household, extra)
        if used_extra is not None:
            extras.append(used_extra)
        if short_extra is not None:
            missing.append(short_extra)

    stored = _store_output(actor, household, recipe, data)

    finish(household, current)
    logger.info("item cooked", extra={"household_id": str(household.pk), "entry_id": current.pk})
    return CookResult(tuple(taken), tuple(extras), tuple(stored), tuple(missing))
