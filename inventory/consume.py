"""Taking an ingredient out of stock across several lines, and storing prepared dishes.

Cooking uses an amount of an ingredient, not a particular line: the lines that expire first are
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
from catalog.models import Ingredient
from households.models import Household
from inventory.errors import InvalidQuantityError
from inventory.models import CustomIngredient, EventKind, StockItem, StockKind
from inventory.services import (
    PORTION_UNIT,
    check_access,
    clean_name,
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


def _lines_of(household: Household, ingredient: Ingredient | CustomIngredient) -> list[StockItem]:
    """The household's lines of this ingredient, locked, earliest expiry first."""
    field = (
        {"custom_ingredient": ingredient}
        if isinstance(ingredient, CustomIngredient)
        else {"ingredient": ingredient}
    )
    return list(
        # of=("self",): the ingredient joins are nullable (see inventory.services.locked_item).
        StockItem.objects.select_for_update(of=("self",))
        .select_related("ingredient", "custom_ingredient")
        .filter(household=household, **field)
        .order_by(F("expiry_date").asc(nulls_last=True), "id")
    )


@transaction.atomic
def consume_ingredient(
    *,
    actor: User,
    household: Household,
    ingredient: Ingredient | CustomIngredient,
    amount: Decimal,
    accepted_default: bool | None = None,
) -> Consumed:
    """Use ``amount`` of an ingredient, earliest-expiring lines first. Never blocks."""
    check_access(actor=actor, household=household)
    if isinstance(ingredient, CustomIngredient) and ingredient.household_id != household.pk:
        raise InvalidQuantityError(_("That item does not exist in this household."))
    if isinstance(ingredient, Ingredient) and ingredient.always_available:
        return Consumed(ZERO, ZERO)  # water and the like are never kept in stock
    if MeasureType(ingredient.measure_type) is MeasureType.LEVEL:
        raise InvalidQuantityError(
            _("Something measured by level is stepped down, not subtracted.")
        )
    wanted = validated_quantity(MeasureType.COUNT, amount, None).amount or ZERO

    remaining = wanted
    for current in _lines_of(household, ingredient):
        if remaining <= ZERO:
            break
        held = current.amount or ZERO
        used = min(held, remaining)
        name = current.display_name
        unit = ingredient.unit
        if used == held:
            log_event(
                actor=actor,
                household=household,
                kind=EventKind.USED,
                item=None,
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
        "ingredient consumed",
        extra={"household_id": str(household.pk), "short": remaining > ZERO},
    )
    return Consumed(taken, remaining)


@transaction.atomic
def add_prepared(
    *,
    actor: User,
    household: Household,
    recipe: Recipe,
    name: str,
    portions: Decimal,
    location: str,
    expiry_date: date | None,
) -> StockItem:
    """Store portions of a dish cooked from a recipe (it is not a bought dish)."""
    check_access(actor=actor, household=household)
    cleaned = clean_name(name, missing=_("Give the dish a name."))
    quantity = validated_quantity(MeasureType.COUNT, portions, None)
    place = valid_location(location)
    ensure_room_for_stock(household)
    item = StockItem.objects.create(
        household=household,
        kind=StockKind.DISH,
        name=cleaned,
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
        item_name=cleaned,
        unit=PORTION_UNIT,
        amount=quantity.amount,
    )
    logger.info(
        "prepared dish stored", extra={"household_id": str(household.pk), "item_id": item.pk}
    )
    return item
