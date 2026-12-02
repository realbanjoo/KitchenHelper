"""Planning rules: add, change and remove planned items, mark them done, eat from stock.

Cooking has its own module (``plans.cooking``). Nothing here changes stock except eating a
prepared dish, which is a normal use of that dish line.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import MeasureType
from catalog.models import Food, visible_foods
from core.i18n import normalize
from households.models import Household
from inventory import removal
from inventory.errors import ItemNotFoundError
from inventory.models import StockItem
from inventory.services import check_access, locked_item
from plans.errors import (
    AlreadyDoneError,
    EntryNotFoundError,
    InvalidEntryError,
    LimitReachedError,
)
from plans.models import (
    MAX_NOTE_LENGTH,
    MAX_PORTIONS,
    MAX_TITLE_LENGTH,
    Kind,
    PlanEntry,
    Status,
)
from plans.pruning import KEEP_DONE, prune_done
from recipes.models import Recipe

logger = logging.getLogger(__name__)

MAX_PLANNED = 60
MAX_BUY_AMOUNT = Decimal(99999)
RECIPE_KINDS = (Kind.COOK, Kind.PREP)


@dataclass(frozen=True)
class EntryInput:
    """What the form sends for one planned item."""

    kind: str
    servings: int = 1
    recipe_name: str = ""
    free_text: str = ""
    note: str = ""
    stock_item_id: int | None = None
    food_name: str = ""
    quantity: Decimal | None = None


@dataclass(frozen=True)
class Eaten:
    """What eating a prepared dish took, and what the line did not hold."""

    eaten: Decimal
    missing: Decimal


@dataclass(frozen=True)
class _Fields:
    kind: str
    recipe: Recipe | None
    stock_item: StockItem | None
    title: str
    servings: int
    note: str
    food: Food | None = None
    quantity: Decimal | None = None


def _resolve_recipe(household: Household, text: str) -> Recipe:
    wanted = normalize(text)
    if wanted:
        visible = Recipe.objects.filter(Q(household__isnull=True) | Q(household=household))
        # On a name clash the household's own recipe wins over the catalog's, on every database.
        for recipe in sorted(visible, key=lambda found: (found.household_id is None, found.pk)):
            if wanted in (normalize(recipe.name_en), normalize(recipe.name_fr)):
                return recipe
    raise InvalidEntryError(
        _("“%(name)s” is not one of your recipes. Pick one from the suggestions.")
        % {"name": text.strip()}
    )


def _resolve_food(household: Household, text: str) -> Food:
    """The food a typed name means, in either language (the catalog's wins a name clash)."""
    wanted = normalize(text)
    if wanted:
        visible = Food.objects.filter(visible_foods(household))
        for food in sorted(visible, key=lambda found: (found.household_id is not None, found.pk)):
            if wanted in (normalize(food.name_en), normalize(food.name_fr)):
                return food
    raise InvalidEntryError(
        _("“%(name)s” is not in the food list. Pick one from the suggestions.")
        % {"name": text.strip()}
    )


def _buy_fields(household: Household, data: EntryInput, note: str) -> _Fields:
    food = _resolve_food(household, data.food_name)
    if food.always_available or food.measure_type == MeasureType.LEVEL:
        raise InvalidEntryError(
            _("%(name)s is not bought by amount. It shows on the list when it runs out.")
            % {"name": food.display_name}
        )
    quantity = data.quantity.quantize(Decimal("0.001")) if data.quantity is not None else None
    if quantity is None or not Decimal(0) < quantity <= MAX_BUY_AMOUNT:
        raise InvalidEntryError(_("Give an amount above zero."))
    return _Fields(data.kind, None, None, food.display_name, 1, note, food, quantity)


def _title(text: str) -> str:
    cleaned = text.strip()
    if not cleaned or len(cleaned) > MAX_TITLE_LENGTH:
        raise InvalidEntryError(
            _("Give it a name of at most %(max)d characters.") % {"max": MAX_TITLE_LENGTH}
        )
    return cleaned


def _validated(household: Household, data: EntryInput) -> _Fields:
    if data.kind not in Kind.values:
        raise InvalidEntryError(_("Choose what to plan."))
    if data.kind != Kind.BUY and not 1 <= data.servings <= MAX_PORTIONS:
        raise InvalidEntryError(
            _("Portions must be between 1 and %(max)d.") % {"max": MAX_PORTIONS}
        )
    note = data.note.strip()
    if len(note) > MAX_NOTE_LENGTH:
        raise InvalidEntryError(
            _("Keep the note under %(max)d characters.") % {"max": MAX_NOTE_LENGTH}
        )
    if data.kind == Kind.BUY:
        return _buy_fields(household, data, note)
    if data.kind in RECIPE_KINDS:
        recipe = _resolve_recipe(household, data.recipe_name)
        title = recipe.name_for(translation.get_language())
        return _Fields(data.kind, recipe, None, title, data.servings, note)
    if data.kind == Kind.STOCK:
        line = None
        if data.stock_item_id is not None:
            line = StockItem.objects.filter(
                pk=data.stock_item_id, household=household, food__measure_type=MeasureType.PORTIONS
            ).first()
        if line is None:
            raise InvalidEntryError(_("Pick a prepared dish from your stock."))
        return _Fields(data.kind, None, line, line.display_name, data.servings, note)
    return _Fields(data.kind, None, None, _title(data.free_text), data.servings, note)


def _locked(household: Household, entry: PlanEntry) -> PlanEntry:
    try:
        return PlanEntry.objects.select_for_update().get(pk=entry.pk, household=household)
    except PlanEntry.DoesNotExist:
        raise EntryNotFoundError(_("That item is no longer in your plan.")) from None


def planned_entry(household: Household, entry: PlanEntry) -> PlanEntry:
    current = _locked(household, entry)
    if current.status == Status.DONE:
        raise AlreadyDoneError(_("This item is already done."))
    return current


@transaction.atomic
def create_entry(*, actor: User, household: Household, data: EntryInput) -> PlanEntry:
    check_access(actor=actor, household=household)
    fields = _validated(household, data)
    Household.objects.select_for_update().get(pk=household.pk)  # so two adds cannot both fit
    planned = PlanEntry.objects.filter(household=household, status=Status.PLANNED).count()
    if planned >= MAX_PLANNED:
        raise LimitReachedError(_("Your plan is full: cook or remove something first."))
    entry = PlanEntry.objects.create(
        household=household,
        kind=fields.kind,
        recipe=fields.recipe,
        stock_item=fields.stock_item,
        food=fields.food,
        quantity=fields.quantity,
        title=fields.title,
        servings=fields.servings,
        note=fields.note,
        created_by=actor,
    )
    logger.info("plan item added", extra={"household_id": str(household.pk), "entry_id": entry.pk})
    return entry


@transaction.atomic
def update_entry(
    *, actor: User, household: Household, entry: PlanEntry, data: EntryInput
) -> PlanEntry:
    check_access(actor=actor, household=household)
    current = planned_entry(household, entry)
    fields = _validated(household, data)
    current.kind, current.recipe, current.stock_item = fields.kind, fields.recipe, fields.stock_item
    current.food, current.quantity = fields.food, fields.quantity
    current.title, current.servings, current.note = fields.title, fields.servings, fields.note
    current.save()
    return current


@transaction.atomic
def delete_entry(*, actor: User, household: Household, entry: PlanEntry) -> None:
    check_access(actor=actor, household=household)
    _locked(household, entry).delete()
    logger.info("plan item removed", extra={"household_id": str(household.pk)})


def finish(household: Household, entry: PlanEntry) -> PlanEntry:
    """Mark a locked, planned entry done and keep the done list short (same transaction)."""
    entry.status = Status.DONE
    entry.done_at = timezone.now()
    entry.save(update_fields=["status", "done_at"])
    prune_done(household, keep=KEEP_DONE)
    return entry


@transaction.atomic
def mark_done(*, actor: User, household: Household, entry: PlanEntry) -> PlanEntry:
    """Finish a buy item. It changes no stock: that happens when it is bought (grocery list)."""
    check_access(actor=actor, household=household)
    current = planned_entry(household, entry)
    if current.kind != Kind.BUY:
        raise InvalidEntryError(_("Cook it, or eat it from stock, to finish this item."))
    return finish(household, current)


@transaction.atomic
def eat_from_stock(
    *, actor: User, household: Household, entry: PlanEntry, portions: Decimal | None = None
) -> Eaten:
    """Eat portions of the planned dish: they leave stock, and the item is done. Never blocks."""
    check_access(actor=actor, household=household)
    current = planned_entry(household, entry)
    if current.kind != Kind.STOCK:
        raise InvalidEntryError(_("Only a dish from stock can be eaten this way."))
    if current.stock_item is None:
        raise InvalidEntryError(_("That dish is no longer in your stock."))
    wanted = portions if portions is not None else Decimal(current.servings)
    try:
        line = locked_item(household=household, item=current.stock_item)
    except ItemNotFoundError:  # removed between the two reads
        raise InvalidEntryError(_("That dish is no longer in your stock.")) from None
    held = line.amount or Decimal(0)
    eaten = min(wanted, held)
    removal.use_stock(
        actor=actor, household=household, item=line, amount=None if eaten == held else eaten
    )
    finish(household, current)
    return Eaten(eaten, wanted - eaten)
