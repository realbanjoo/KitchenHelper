"""Recording shopping: what the user confirmed reaches stock, all or nothing.

The grocery list itself is never stored (see ``groceries.queries``). Recording shopping calls the
inventory and plan rules (add stock, renew a level, store a dish, own a tool) inside one
transaction, so a failing line leaves everything as it was.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import Level, MeasureType
from catalog.models import Tool
from groceries import queries
from groceries.errors import InvalidShoppingError, StaleListError
from households.models import Household
from inventory import services as stock_services
from inventory import tools as tool_services
from inventory.defaults import format_portions, format_quantity, is_default, level_label
from inventory.models import StockItem, StockKind
from plans.models import Kind, PlanEntry, Status

logger = logging.getLogger(__name__)

MAX_LINES = 100


@dataclass(frozen=True)
class BoughtIngredient:
    """An ingredient line the user confirmed. ``amount`` is None for a level ingredient."""

    key: str
    amount: Decimal | None
    location: str
    expiry_date: date | None


@dataclass(frozen=True)
class BoughtMeal:
    """A ready meal the user confirmed."""

    entry_id: int
    portions: Decimal
    location: str
    expiry_date: date | None


@dataclass(frozen=True)
class ShoppingInput:
    """What the user confirmed after shopping. Tools are the list's tokens (key or custom name)."""

    ingredients: tuple[BoughtIngredient, ...] = ()
    meals: tuple[BoughtMeal, ...] = ()
    tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class BoughtLine:
    label: str
    text: str


@dataclass(frozen=True)
class ShoppingResult:
    ingredients: tuple[BoughtLine, ...]
    meals: tuple[BoughtLine, ...]
    tools: tuple[BoughtLine, ...]


def _buy_ingredient(
    actor: User, household: Household, line: queries.GroceryLine, bought: BoughtIngredient
) -> BoughtLine:
    item = line.item
    measure = MeasureType(item.measure_type)
    if measure is MeasureType.LEVEL:
        if bought.amount is not None:
            raise InvalidShoppingError(_("Something measured by level has no amount."))
        _renew_level(actor, household, line, bought)
        return BoughtLine(line.label, level_label(Level.FULL))
    stock_services.add_stock(
        actor=actor,
        household=household,
        ingredient=item,
        amount=bought.amount,
        level=None,
        location=bought.location,
        expiry_date=bought.expiry_date,
        accepted_default=is_default(
            line.suggestion,
            amount=bought.amount,
            level=None,
            location=bought.location,
            expiry_date=bought.expiry_date,
        ),
    )
    return BoughtLine(line.label, format_quantity(measure, bought.amount, None))


def _renew_level(
    actor: User, household: Household, line: queries.GroceryLine, bought: BoughtIngredient
) -> None:
    """Put a level ingredient back to full: renew its "out" lot, or add a full one."""
    field = stock_services.stock_filter(line.item)
    out_lot = (
        StockItem.objects.filter(
            household=household, kind=StockKind.INGREDIENT, level=Level.OUT, **field
        )
        .order_by("id")
        .first()
    )
    if out_lot is None:
        stock_services.add_stock(
            actor=actor,
            household=household,
            ingredient=line.item,
            amount=None,
            level=Level.FULL,
            location=bought.location,
            expiry_date=bought.expiry_date,
            accepted_default=is_default(
                line.suggestion,
                amount=None,
                level=Level.FULL,
                location=bought.location,
                expiry_date=bought.expiry_date,
            ),
        )
        return
    stock_services.edit_stock(
        actor=actor,
        household=household,
        item=out_lot,
        amount=None,
        level=Level.FULL,
        location=bought.location,
        expiry_date=bought.expiry_date,
        note=out_lot.note,
    )


def _buy_meal(actor: User, household: Household, bought: BoughtMeal) -> BoughtLine:
    """A bought ready meal joins stock as a dish; its plan item becomes "eat from stock"."""
    try:
        entry = PlanEntry.objects.select_for_update().get(
            pk=bought.entry_id, household=household, kind=Kind.BOUGHT, status=Status.PLANNED
        )
    except PlanEntry.DoesNotExist:
        raise StaleListError(_("That meal is no longer on your list.")) from None
    dish = stock_services.add_dish(
        actor=actor,
        household=household,
        name=entry.title,
        portions=bought.portions,
        location=bought.location,
        expiry_date=bought.expiry_date,
    )
    entry.kind, entry.stock_item = Kind.STOCK, dish
    entry.save(update_fields=["kind", "stock_item"])
    return BoughtLine(entry.title, format_portions(bought.portions))


@transaction.atomic
def record_shopping(*, actor: User, household: Household, data: ShoppingInput) -> ShoppingResult:
    """Apply what the user confirmed after shopping. Every line must still be on the list."""
    stock_services.check_access(actor=actor, household=household)
    if len(data.ingredients) + len(data.meals) + len(data.tools) > MAX_LINES:
        raise InvalidShoppingError(
            _("That is too many lines at once (the limit is %(max)d).") % {"max": MAX_LINES}
        )
    # One shopper at a time, before reading the list: a double submit or a cook finishing meanwhile
    # then sees the new stock and gets a stale list, and stock locks are taken in a single order.
    Household.objects.select_for_update().get(pk=household.pk)
    current = queries.grocery_list(household)
    by_key = {line.key: line for line in (*current.ingredients, *current.running_out)}
    meal_ids = {meal.entry.pk for meal in current.meals}
    tools = {tool.token: tool for tool in current.tools}
    stale = (
        any(bought.key not in by_key for bought in data.ingredients)
        or any(bought.entry_id not in meal_ids for bought in data.meals)
        or any(token not in tools for token in data.tools)
    )
    if stale:
        raise StaleListError(_("Your list changed. Check it again."))

    meals = tuple(
        _buy_meal(actor, household, b) for b in sorted(data.meals, key=lambda m: m.entry_id)
    )
    ingredients = tuple(
        _buy_ingredient(actor, household, by_key[b.key], b) for b in data.ingredients
    )
    owned: list[BoughtLine] = []
    for token in data.tools:
        tool = tools[token]
        if tool.key is not None:
            tool_services.set_tool_owned(
                actor=actor, household=household, tool=Tool.objects.get(key=tool.key), owned=True
            )
        else:
            tool_services.add_custom_tool(actor=actor, household=household, name=tool.label)
        owned.append(BoughtLine(tool.label, _("owned")))
    logger.info(
        "shopping recorded: %d ingredients, %d meals, %d tools in household %s",
        len(ingredients),
        len(meals),
        len(owned),
        household.pk,
    )
    return ShoppingResult(ingredients, meals, tuple(owned))
