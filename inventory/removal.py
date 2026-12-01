"""Inventory rules for taking food out of stock: using it, moving it and discarding it."""

import logging
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import Level, MeasureType, step_down
from households.models import Household
from inventory.defaults import plain_decimal
from inventory.errors import AlreadyOutError, InvalidQuantityError, NotEnoughStockError
from inventory.models import DiscardReason, EventKind, StockItem
from inventory.services import (
    check_access,
    ensure_room_for_stock,
    locked_item,
    log_event,
    unit_of,
    valid_location,
    validated_quantity,
)

logger = logging.getLogger(__name__)


@transaction.atomic
def use_stock(
    *, actor: User, household: Household, item: StockItem, amount: Decimal | None
) -> StockItem | None:
    """Use some (or all, when ``amount`` is None) of a line. Returns the line, or None if gone.

    A level item steps down one level and the line stays, even at "out" (Phase 5 reads it as
    "needs buying"). An amount line that reaches zero is removed.
    """
    check_access(actor=actor, household=household)
    current = locked_item(household=household, item=item)
    name, unit = current.display_name, unit_of(current)
    if current.measure_type is MeasureType.LEVEL:
        lower = step_down(Level(current.level)).value
        if lower == current.level:
            raise AlreadyOutError(_("It is already out."))
        current.level = lower
        current.save(update_fields=["level", "updated_at"])
        log_event(
            actor=actor,
            household=household,
            kind=EventKind.USED,
            item=current,
            item_name=name,
            unit=unit,
            level=current.level,
        )
        return current

    remaining = current.amount or Decimal(0)
    used = (
        remaining if amount is None else validated_quantity(MeasureType.COUNT, amount, None).amount
    )
    if used is None or used > remaining:
        raise NotEnoughStockError(
            _("There is not that much left: only %(left)s.") % {"left": plain_decimal(remaining)}
        )
    if used == remaining:
        log_event(
            actor=actor,
            household=household,
            kind=EventKind.USED,
            item=None,
            ingredient=current.ingredient,
            item_name=name,
            unit=unit,
            amount=used,
        )
        current.delete()
        logger.info("stock used up", extra={"household_id": str(household.pk)})
        return None
    current.amount = remaining - used
    current.save(update_fields=["amount", "updated_at"])
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.USED,
        item=current,
        item_name=name,
        unit=unit,
        amount=used,
    )
    return current


@transaction.atomic
def move_stock(
    *,
    actor: User,
    household: Household,
    item: StockItem,
    location: str,
    expiry_date: date | None,
    portions: Decimal | None,
) -> StockItem:
    """Move a line (or ``portions`` of it) to another place with a new date, entered by hand.

    Moving part of a line splits it, so each part keeps its own place and expiry.
    """
    check_access(actor=actor, household=household)
    current = locked_item(household=household, item=item)
    place = valid_location(location)
    name, unit = current.display_name, unit_of(current)
    remaining = current.amount

    if portions is None or portions == remaining:
        moved = current
        moved.location, moved.expiry_date = place, expiry_date
        moved.save(update_fields=["location", "expiry_date", "updated_at"])
    else:
        if remaining is None:
            raise InvalidQuantityError(_("Something measured by level cannot be split."))
        part = validated_quantity(MeasureType.COUNT, portions, None).amount or Decimal(0)
        if part > remaining:
            raise NotEnoughStockError(
                _("There is not that much left: only %(left)s.")
                % {"left": plain_decimal(remaining)}
            )
        ensure_room_for_stock(household)
        current.amount = remaining - part
        current.save(update_fields=["amount", "updated_at"])
        moved = StockItem.objects.create(
            household=household,
            kind=current.kind,
            ingredient=current.ingredient,
            custom_ingredient=current.custom_ingredient,
            name=current.name,
            source_recipe=current.source_recipe,
            amount=part,
            location=place,
            expiry_date=expiry_date,
            note=current.note,
        )
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.MOVED,
        item=moved,
        item_name=name,
        unit=unit,
        amount=moved.amount,
        level=moved.level,
    )
    return moved


@transaction.atomic
def discard_stock(*, actor: User, household: Household, item: StockItem, reason: str = "") -> None:
    """Throw a line away and record what, and why when the user said (waste is measured)."""
    check_access(actor=actor, household=household)
    if reason and reason not in DiscardReason.values:
        raise InvalidQuantityError(_("Choose why it is being thrown away."))
    current = locked_item(household=household, item=item)
    log_event(
        actor=actor,
        household=household,
        kind=EventKind.DISCARDED,
        item=None,
        ingredient=current.ingredient,
        item_name=current.display_name,
        unit=unit_of(current),
        amount=current.amount,
        level=current.level,
        reason=reason,
    )
    current.delete()
    logger.info("stock discarded", extra={"household_id": str(household.pk), "reason": reason})
