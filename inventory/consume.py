"""Taking a food out of stock across several lines, and storing prepared dishes.

Cooking uses an amount of a food, not a particular line: the lines that expire first are
used first (undated lines last). Asking for more than the household holds takes what exists and
reports the rest, so cooking is never blocked by a stock list that drifted from reality.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import MeasureType
from catalog.models import Food
from households.models import Household
from households.services import require_member_or_admin
from inventory.errors import InvalidQuantityError
from inventory.models import EventKind, StockItem
from inventory.services import (
    ensure_room_for_stock,
    log_event,
    valid_location,
    validated_quantity,
)

if TYPE_CHECKING:  # recipes depends on inventory: no runtime import the other way round
    from recipes.models import Recipe

logger = logging.getLogger(__name__)

ZERO = Decimal(0)


@dataclass(frozen=True)
class Consumed:
    """What cooking took from stock, and what stock did not hold."""

    taken: Decimal
    missing: Decimal


def _lines_of(household: Household, food: Food) -> list[StockItem]:
    """The household's lines of this food, locked, earliest expiry first."""
    return list(
        # of=("self",): lock the stock lines only (see inventory.services.locked_item).
        StockItem.objects.select_for_update(of=("self",))
        .select_related("food")
        .filter(household=household, food=food)
        .order_by(F("expiry_date").asc(nulls_last=True), "id")
    )


@transaction.atomic
def consume_food(
    *,
    actor: User,
    household: Household,
    food: Food,
    amount: Decimal,
    accepted_default: bool | None = None,
) -> Consumed:
    """Use ``amount`` of a food, earliest-expiring lines first. Never blocks."""
    require_member_or_admin(actor=actor, household=household)
    if food.household_id not in (None, household.pk):
        raise InvalidQuantityError(_("That item does not exist in this household."))
    if food.always_available:
        return Consumed(ZERO, ZERO)  # water and the like are never kept in stock
    if MeasureType(food.measure_type) is MeasureType.LEVEL:
        raise InvalidQuantityError(
            _("Something measured by level is stepped down, not subtracted.")
        )
    wanted = validated_quantity(MeasureType.COUNT, amount, None).amount or ZERO

    remaining = wanted
    for current in _lines_of(household, food):
        if remaining <= ZERO:
            break
        held = current.amount or ZERO
        used = min(held, remaining)
        name = current.display_name
        unit = food.unit
        if used == held:
            log_event(
                actor=actor,
                household=household,
                kind=EventKind.USED,
                item=None,
                food=current.food,
                item_name=name,
                unit=unit,
                amount=used,
                accepted_default=accepted_default,
            )
            current.delete()
        else:
            current.amount = held - used
            current.save(update_fields=["amount", "updated_at"])
            log_event(
                actor=actor,
                household=household,
                kind=EventKind.USED,
                item=current,
                item_name=name,
                unit=unit,
                amount=used,
                accepted_default=accepted_default,
            )
        remaining -= used
    taken = wanted - remaining
    logger.info(
        "food consumed",
        extra={"household_id": str(household.pk), "short": remaining > ZERO},
    )
    return Consumed(taken, remaining)


@transaction.atomic
def add_prepared(
    *,
    actor: User,
    household: Household,
    recipe: Recipe,
    food: Food,
    amount: Decimal,
    location: str,
    expiry_date: date | None,
) -> StockItem:
    """Store some of the food a recipe makes, with the recipe it came from (a new stock line)."""
    require_member_or_admin(actor=actor, household=household)
    if food.household_id not in (None, household.pk):
        raise InvalidQuantityError(_("That item does not exist in this household."))
    if MeasureType(food.measure_type) is MeasureType.LEVEL or food.always_available:
        raise InvalidQuantityError(
            _("%(name)s cannot be kept this way.") % {"name": food.display_name}
        )
    quantity = validated_quantity(MeasureType(food.measure_type), amount, None)
    place = valid_location(location)
    ensure_room_for_stock(household)
    item = StockItem.objects.create(
        household=household,
        food=food,
        source_recipe=recipe,
        amount=quantity.amount,
        location=place,
        expiry_date=expiry_date,
    )
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.PREPARED,
        item=item,
        item_name=food.display_name,
        unit=food.unit,
        amount=quantity.amount,
    )
    logger.info(
        "prepared food stored", extra={"household_id": str(household.pk), "item_id": item.pk}
    )
    return item
