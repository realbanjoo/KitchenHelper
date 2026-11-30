"""Reading stock for display: the sorted list and the recent history."""

from dataclasses import dataclass
from datetime import date

from django.utils import timezone

from catalog.measures import Level
from households.models import Household
from inventory.defaults import ExpiryStatus, expiry_status, format_portions, format_quantity
from inventory.models import StockEvent, StockItem, StockKind

DEFAULT_HISTORY_LIMIT = 50


@dataclass(frozen=True)
class StockRow:
    """One stock line, ready to show."""

    item: StockItem
    label: str
    quantity_text: str
    expiry: ExpiryStatus


def _row(item: StockItem, today: date) -> StockRow:
    if item.kind == StockKind.DISH and item.amount is not None:
        quantity_text = format_portions(item.amount)
    else:
        level = Level(item.level) if item.level else None
        quantity_text = format_quantity(item.measure_type, item.amount, level)
    return StockRow(item, item.display_name, quantity_text, expiry_status(item.expiry_date, today))


def stock_for_household(
    household: Household, *, location: str | None = None, today: date | None = None
) -> list[StockRow]:
    """The household's stock, soonest expiry first, undated lines last, then by name.

    One database query, however many lines there are.
    """
    day = today if today is not None else timezone.localdate()
    lines = StockItem.objects.filter(household=household).select_related(
        "ingredient", "custom_ingredient"
    )
    if location:
        lines = lines.filter(location=location)
    rows = [_row(item, day) for item in lines]
    rows.sort(
        key=lambda row: (
            row.item.expiry_date is None,
            row.item.expiry_date or date.max,
            row.label.casefold(),
        )
    )
    return rows


def recent_events(household: Household, limit: int = DEFAULT_HISTORY_LIMIT) -> list[StockEvent]:
    """The latest changes to the household's stock, newest first."""
    return list(StockEvent.objects.filter(household=household).select_related("actor")[:limit])
