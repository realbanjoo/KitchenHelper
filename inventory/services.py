"""Inventory rules: putting food into stock, correcting it, and creating the household's own foods.

Taking food out (using, moving, discarding) lives in ``inventory/removal.py``.
"""

import logging
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import UNIT_FOR, Level, MeasureType, Quantity, StorageLocation
from catalog.models import Aisle, Food
from households import services as household_services
from households.models import Household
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


def check_access(*, actor: User, household: Household) -> None:
    """Only members of the household (and admins) may touch its stock."""
    household_services.require_member_or_admin(actor=actor, household=household)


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
        created_at=timezone.now(),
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
    check_access(actor=actor, household=household)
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


def dish_food(*, actor: User, household: Household, name: str, location: str = "fridge") -> Food:
    """The household's food of this name counted in portions, created the first time it is used."""
    check_access(actor=actor, household=household)
    cleaned = clean_name(name, missing=_("Give the dish a name."))
    found = Food.objects.filter(household=household, name_en__iexact=cleaned).first()
    if found is None:
        try:
            return create_food(
                actor=actor,
                household=household,
                name=cleaned,
                measure_type=MeasureType.PORTIONS,
                default_location=location,
            )
        except DuplicateNameError:  # a concurrent request created it just now: use that one
            found = Food.objects.filter(household=household, name_en__iexact=cleaned).first()
            if found is None:
                raise
    if found.measure_type != MeasureType.PORTIONS:
        raise DuplicateNameError(
            _("You already have a food with this name that is not counted in portions.")
        )
    return found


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
    check_access(actor=actor, household=household)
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
    check_access(actor=actor, household=household)
    cleaned = clean_name(name, missing=_("Give it a name."))
    if Food.objects.filter(household=household).count() >= MAX_HOUSEHOLD_FOODS:
        raise LimitReachedError(_("You have as many foods of your own as are allowed."))
    if Food.objects.filter(household=household, name_en__iexact=cleaned).exists():
        raise DuplicateNameError(_("You already have something with this name."))
    try:
        with transaction.atomic():
            return Food.objects.create(
                household=household,
                name_en=cleaned,
                measure_type=measure_type.value,
                unit=UNIT_FOR[measure_type],
                default_location=valid_location(default_location),
                default_shelf_life_days=default_shelf_life_days,
                aisle=valid_aisle(aisle),
            )
    except IntegrityError:
        raise DuplicateNameError(_("You already have something with this name.")) from None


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
