"""Rules for the grocery items a household adds by hand."""

from __future__ import annotations

import logging

from django.db import transaction
from django.utils.translation import gettext as _

from accounts.models import User
from groceries.errors import InvalidManualItemError
from groceries.models import (
    MAX_MANUAL_ITEMS,
    MAX_NAME_LENGTH,
    MAX_QUANTITY_LENGTH,
    MAX_UNIT_LENGTH,
    ManualGroceryItem,
)
from households.models import Household
from households.services import require_member_or_admin

logger = logging.getLogger(__name__)


def _clean(value: str, limit: int, message: str) -> str:
    text = " ".join(value.split())
    if len(text) > limit:
        raise InvalidManualItemError(message % {"max": limit})
    return text


@transaction.atomic
def add_item(
    *, actor: User, household: Household, name: str, quantity: str = "", unit: str = ""
) -> ManualGroceryItem:
    """Add one item. Only the name is required; the quantity and unit are free text."""
    require_member_or_admin(actor=actor, household=household)
    clean_name = _clean(name, MAX_NAME_LENGTH, _("The name is too long (%(max)d characters)."))
    if not clean_name:
        raise InvalidManualItemError(_("Enter what you need."))
    clean_quantity = _clean(
        quantity, MAX_QUANTITY_LENGTH, _("The quantity is too long (%(max)d characters).")
    )
    clean_unit = _clean(unit, MAX_UNIT_LENGTH, _("The unit is too long (%(max)d characters)."))
    Household.objects.select_for_update().get(pk=household.pk)
    if ManualGroceryItem.objects.filter(household=household).count() >= MAX_MANUAL_ITEMS:
        raise InvalidManualItemError(
            _("Your own list is full (the limit is %(max)d items). Remove some first.")
            % {"max": MAX_MANUAL_ITEMS}
        )
    item = ManualGroceryItem.objects.create(
        household=household,
        name=clean_name,
        quantity=clean_quantity,
        unit=clean_unit,
        created_by=actor,
    )
    logger.info("manual grocery item added in household %s", household.pk)
    return item


def _own_item(household: Household, item_id: int) -> ManualGroceryItem:
    """The item, only if it belongs to this household (otherwise ``DoesNotExist``)."""
    return ManualGroceryItem.objects.select_for_update().get(pk=item_id, household=household)


@transaction.atomic
def set_done(*, actor: User, household: Household, item_id: int, done: bool) -> ManualGroceryItem:
    """Tick or untick an item."""
    require_member_or_admin(actor=actor, household=household)
    item = _own_item(household, item_id)
    item.done = done
    item.save(update_fields=["done"])
    return item


@transaction.atomic
def remove_item(*, actor: User, household: Household, item_id: int) -> None:
    require_member_or_admin(actor=actor, household=household)
    _own_item(household, item_id).delete()


@transaction.atomic
def clear_done(*, actor: User, household: Household) -> int:
    """Remove every ticked item. Returns how many were removed."""
    require_member_or_admin(actor=actor, household=household)
    removed, _by_model = ManualGroceryItem.objects.filter(household=household, done=True).delete()
    return removed
