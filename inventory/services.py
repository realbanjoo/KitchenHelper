"""Inventory rules: putting food into stock, correcting it, and creating the household's own foods.

Taking food out (using, moving, discarding) lives in ``inventory/removal.py``.
"""

import logging
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from accounts.models import User
from catalog import lookup
from catalog.measures import UNIT_FOR, Level, MeasureType, Quantity, StorageLocation, step_up
from catalog.models import Aisle, Food
from core import clock
from households.models import Household
from households.services import require_member_or_admin
from inventory.errors import (
    AlwaysAvailableError,
    DuplicateNameError,
    InvalidQuantityError,
    ItemNotFoundError,
    LimitReachedError,
)
from inventory.models import EventKind, StockEvent, StockItem

logger = logging.getLogger(__name__)

MAX_AMOUNT = Decimal(10**7)  # the amount column holds 7 digits before the decimal point
PORTION_UNIT = UNIT_FOR[MeasureType.PORTIONS]
# Server-side limits: the HTML limits can be bypassed, and nothing else bounds what one household
# can store.
MAX_NAME_LENGTH = 120
MAX_NOTE_LENGTH = 200
MAX_STOCK_LINES = 2000
MAX_HOUSEHOLD_FOODS = 1000


def log_event(
    *,
    actor: User,
    household: Household,
    kind: str,
    item: StockItem | None,
    item_name: str,
    unit: str,
    amount: Decimal | None = None,
    level: str = "",
    reason: str = "",
    accepted_default: bool | None = None,
    food: Food | None = None,
) -> StockEvent:
    """Record what happened. The name and amount are copied because the line may be deleted.

    ``food`` is the food (taken from ``item`` when omitted): the history shows its name in the
    reader's language, so pass it when the line is being deleted.
    """
    if food is None and item is not None:
        food = item.food
    return StockEvent.objects.create(
        household=household,
        item=item,
        food=food,
        kind=kind,
        item_name=item_name,
        unit=unit,
        amount=amount,
        level=level,
        reason=reason,
        accepted_default=accepted_default,
        actor=actor,
        created_at=clock.action_time(),
    )


def validated_quantity(
    measure_type: MeasureType, amount: Decimal | None, level: Level | None
) -> Quantity:
    """Build a Quantity, turning every problem into a message a person can act on."""
    try:
        quantity = Quantity(measure_type, amount=amount, level=level)
    except ValueError:
        raise InvalidQuantityError(
            _("Enter an amount with at most 3 decimals, or choose a level.")
        ) from None
    if quantity.amount is not None:
        if quantity.amount <= 0:
            raise InvalidQuantityError(_("The amount must be more than zero."))
        if quantity.amount >= MAX_AMOUNT:
            raise InvalidQuantityError(_("That amount is too large."))
    return quantity


def clean_name(name: str, *, missing: str) -> str:
    """Trim a free-text name; refuse an empty or over-long one."""
    cleaned = name.strip()
    if not cleaned:
        raise InvalidQuantityError(missing)
    if len(cleaned) > MAX_NAME_LENGTH:
        raise InvalidQuantityError(
            _("Keep it under %(max)s characters.") % {"max": MAX_NAME_LENGTH}
        )
    return cleaned


def ensure_room_for_stock(household: Household) -> None:
    """Refuse a new stock line when the household already holds the maximum."""
    if StockItem.objects.filter(household=household).count() >= MAX_STOCK_LINES:
        raise LimitReachedError(_("Your stock is full: remove some items before adding more."))


def valid_location(location: str) -> str:
    try:
        return StorageLocation(location).value
    except ValueError:
        raise InvalidQuantityError(_("Choose where it is kept.")) from None


def valid_aisle(aisle: str) -> str:
    try:
        return Aisle(aisle).value
    except ValueError:
        raise InvalidQuantityError(_("Choose an aisle from the list.")) from None


def _food_parts(food: Food, household: Household) -> tuple[MeasureType, str, str]:
    """The measure type, unit and display name of a food this household may use."""
    if food.household_id not in (None, household.pk):
        raise ItemNotFoundError(_("That item does not exist in this household."))
    if food.always_available:
        raise AlwaysAvailableError(
            _("%(name)s is always at hand, so it is not kept in stock.")
            % {"name": food.display_name}
        )
    return MeasureType(food.measure_type), food.unit, food.display_name


@transaction.atomic
def add_stock(
    *,
    actor: User,
    household: Household,
    food: Food,
    amount: Decimal | None,
    level: Level | None,
    location: str,
    expiry_date: date | None,
    accepted_default: bool = False,
    source_recipe_id: int | None = None,
) -> StockItem:
    """Add food to the household's stock as a new line."""
    require_member_or_admin(actor=actor, household=household)
    measure_type, unit, name = _food_parts(food, household)
    quantity = validated_quantity(measure_type, amount, level)
    ensure_room_for_stock(household)
    item = StockItem.objects.create(
        household=household,
        food=food,
        source_recipe_id=source_recipe_id,
        amount=quantity.amount,
        level=quantity.level.value if quantity.level else "",
        location=valid_location(location),
        expiry_date=expiry_date,
    )
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.SHOPPED,
        item=item,
        item_name=name,
        unit=unit,
        amount=quantity.amount,
        level=item.level,
        accepted_default=accepted_default,
    )
    logger.info("stock added", extra={"household_id": str(household.pk), "item_id": item.pk})
    return item


def _catalog_food_named(name: str) -> Food | None:
    """The catalog food with this name in either language, ignoring case and accents."""
    return lookup.food_named(None, name)


def dish_food(
    *,
    actor: User,
    household: Household,
    name: str,
    location: str = "fridge",
    aliases: tuple[str, ...] = (),
) -> Food:
    """The food of this name counted in portions, created the first time it is used.

    A catalog food counted in portions is used as it is. When the name is already taken by a food
    measured another way (catalog or the household's own), the dish becomes "<name> (dish)", so
    cooking or shopping never fails on a name. ``aliases`` are other names of the same dish (a
    recipe's name in the other language): an existing household dish under one of them is reused.
    """
    require_member_or_admin(actor=actor, household=household)
    cleaned = clean_name(name, missing=_("Give the dish a name."))
    label = cleaned
    for _attempt in range(1, 50):
        for candidate in (label, *aliases):
            catalog = _catalog_food_named(candidate)
            if catalog is not None and catalog.measure_type == MeasureType.PORTIONS:
                return catalog
            own = lookup.household_food_named(household, candidate)
            if own is not None and own.measure_type == MeasureType.PORTIONS:
                return own
        taken = (
            _catalog_food_named(label) is not None
            or lookup.household_food_named(household, label) is not None
        )
        if not taken:
            return _new_food(
                household=household,
                name=label,
                measure_type=MeasureType.PORTIONS,
                default_location=location,
            )
        dish_word = _("dish")
        suffix = "" if _attempt == 1 else f" {_attempt}"
        label = f"{cleaned} ({dish_word}{suffix})"
    raise DuplicateNameError(_("You already have something with this name."))


@transaction.atomic
def add_dish(
    *,
    actor: User,
    household: Household,
    name: str,
    portions: Decimal,
    location: str,
    expiry_date: date | None,
    source_recipe_id: int | None = None,
) -> StockItem:
    """Add a bought or hand-entered dish: stock of the household's food of that name."""
    food = dish_food(actor=actor, household=household, name=name, location=location)
    return add_stock(
        actor=actor,
        household=household,
        food=food,
        amount=portions,
        level=None,
        location=location,
        expiry_date=expiry_date,
        source_recipe_id=source_recipe_id,
    )


@transaction.atomic
def edit_stock(
    *,
    actor: User,
    household: Household,
    item: StockItem,
    amount: Decimal | None,
    level: Level | None,
    location: str,
    expiry_date: date | None,
    note: str,
) -> StockItem:
    """Correct a line's amount (or level), place, date or note."""
    require_member_or_admin(actor=actor, household=household)
    current = locked_item(household=household, item=item)
    quantity = validated_quantity(current.measure_type, amount, level)
    if len(note.strip()) > MAX_NOTE_LENGTH:
        raise InvalidQuantityError(
            _("Keep it under %(max)s characters.") % {"max": MAX_NOTE_LENGTH}
        )
    current.amount = quantity.amount
    current.level = quantity.level.value if quantity.level else ""
    current.location = valid_location(location)
    current.expiry_date = expiry_date
    current.note = note.strip()
    current.save()
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.EDITED,
        item=current,
        item_name=current.display_name,
        unit=unit_of(current),
        amount=current.amount,
        level=current.level,
    )
    return current


@transaction.atomic
def adjust_amount(
    *, actor: User, household: Household, item: StockItem, amount: Decimal | None
) -> StockItem:
    """Add ``amount`` to the same line (+ on the stock table); a level line goes one level up.

    Place and expiry never change. Logged as an edit.
    """
    require_member_or_admin(actor=actor, household=household)
    current = locked_item(household=household, item=item)
    if current.measure_type is MeasureType.LEVEL:
        higher = step_up(Level(current.level))
        if higher == current.level:
            raise InvalidQuantityError(_("It is already full."))
        current.level = higher.value
    else:
        extra = validated_quantity(MeasureType.COUNT, amount, None).amount
        current.amount = (current.amount or Decimal(0)) + (extra or Decimal(0))
    current.save(update_fields=["amount", "level", "updated_at"])
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.EDITED,
        item=current,
        item_name=current.display_name,
        unit=unit_of(current),
        amount=current.amount,
        level=current.level,
    )
    return current


def _new_food(
    *,
    household: Household,
    name: str,
    measure_type: MeasureType,
    default_location: str = StorageLocation.PANTRY.value,
    default_shelf_life_days: int | None = None,
    aisle: str = Aisle.OTHER.value,
) -> Food:
    try:
        with transaction.atomic():
            return Food.objects.create(
                household=household,
                name_en=name,
                measure_type=measure_type.value,
                unit=UNIT_FOR[measure_type],
                default_location=valid_location(default_location),
                default_shelf_life_days=default_shelf_life_days,
                aisle=valid_aisle(aisle),
            )
    except IntegrityError:
        raise DuplicateNameError(_("You already have something with this name.")) from None


@transaction.atomic
def create_food(
    *,
    actor: User,
    household: Household,
    name: str,
    measure_type: MeasureType,
    default_location: str = StorageLocation.PANTRY.value,
    default_shelf_life_days: int | None = None,
    aisle: str = Aisle.OTHER.value,
) -> Food:
    """Add a food that only this household sees ("not in the list"). It has one name."""
    require_member_or_admin(actor=actor, household=household)
    cleaned = clean_name(name, missing=_("Give it a name."))
    if Food.objects.filter(household=household).count() >= MAX_HOUSEHOLD_FOODS:
        raise LimitReachedError(_("You have as many foods of your own as are allowed."))
    if lookup.household_food_named(household, cleaned) is not None:
        raise DuplicateNameError(_("You already have something with this name."))
    if _catalog_food_named(cleaned) is not None:
        raise DuplicateNameError(_("That food is already in the shared list: search for it."))
    return _new_food(
        household=household,
        name=cleaned,
        measure_type=measure_type,
        default_location=default_location,
        default_shelf_life_days=default_shelf_life_days,
        aisle=aisle,
    )


def food_by_name(*, actor: User, household: Household, name: str) -> Food | None:
    """The food this household would mean by ``name``: the catalog's or its own, accents and
    case ignored, in either language. None when there is no such food."""
    require_member_or_admin(actor=actor, household=household)
    return lookup.food_named(household, name)


@transaction.atomic
def add_stock_by_name(
    *,
    actor: User,
    household: Household,
    name: str,
    measure_type: MeasureType,
    amount: Decimal | None,
    level: Level | None,
    location: str,
    expiry_date: date | None,
) -> StockItem:
    """Add stock for a food named on the phone: the catalog's or the household's own food of that
    name, or a new own food when there is none. A name that means a food measured another way is
    refused (the amount would be read in the wrong unit)."""
    food = food_by_name(actor=actor, household=household, name=name)
    if food is None:
        food = create_food(
            actor=actor,
            household=household,
            name=name,
            measure_type=measure_type,
            default_location=location,
        )
    elif food.measure_type != measure_type.value:
        raise InvalidQuantityError(
            _("%(name)s is measured differently from what you entered.") % {"name": food.name_en}
        )
    return add_stock(
        actor=actor,
        household=household,
        food=food,
        amount=amount,
        level=level,
        location=location,
        expiry_date=expiry_date,
    )


def unit_of(item: StockItem) -> str:
    """The unit a line is counted in."""
    return item.food.unit


def locked_item(*, household: Household, item: StockItem) -> StockItem:
    """Re-read a line inside the transaction, locked, and only if it is in this household."""
    try:
        return (
            # of=("self",): lock the stock line only, not the food it joins. SQLite ignores the
            # lock altogether.
            StockItem.objects.select_for_update(of=("self",))
            .select_related("food")
            .get(pk=item.pk, household=household)
        )
    except StockItem.DoesNotExist:
        raise ItemNotFoundError(_("That item is no longer in your stock.")) from None
