"""Reading stock for display: the sorted list and the recent history."""

from dataclasses import dataclass
from datetime import date

from django.utils import timezone

from catalog.measures import Level, MeasureType
from catalog.models import Food
from households.models import Household
from inventory.defaults import (
    ExpiryStatus,
    expiry_status,
    format_portions,
    format_quantity,
    level_label,
)
from inventory.models import EventKind, StockEvent, StockItem

DEFAULT_HISTORY_LIMIT = 50


@dataclass(frozen=True)
class StockRow:
    """One stock line, ready to show."""

    item: StockItem
    label: str
    quantity_text: str
    expiry: ExpiryStatus
    source: str = ""  # the recipe a prepared dish was cooked from

    @property
    def _soon(self) -> bool:
        return self.expiry.state == "soon"

    @property
    def aisle(self) -> str:
        return str(self.item.food.aisle)

    @property
    def use_key(self) -> str:
        """The food key (as in the plan and the grocery list) of a line expiring soon."""
        item = self.item
        if not self._soon or item.food.is_portions or item.level == Level.OUT:
            return ""
        return f"f:{item.food_id}"


def _row(item: StockItem, today: date) -> StockRow:
    level = Level(item.level) if item.level else None
    quantity_text = format_quantity(item.measure_type, item.amount, level)
    source = item.source_recipe.display_name if item.source_recipe is not None else ""
    return StockRow(
        item, item.display_name, quantity_text, expiry_status(item.expiry_date, today), source
    )


def stock_for_household(
    household: Household, *, location: str | None = None, today: date | None = None
) -> list[StockRow]:
    """The household's stock, soonest expiry first, undated lines last, then by name.

    One database query, however many lines there are.
    """
    day = today if today is not None else timezone.localdate()
    lines = StockItem.objects.filter(household=household).select_related("food", "source_recipe")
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
    return list(
        StockEvent.objects.filter(household=household).select_related("actor", "food")[:limit]
    )


UNIT_MEASURE = {
    "g": MeasureType.WEIGHT,
    "ml": MeasureType.VOLUME,
    "item": MeasureType.COUNT,
}


@dataclass(frozen=True)
class EventRow:
    """One history entry, ready to show."""

    event: StockEvent
    text: str


def describe_event(event: StockEvent) -> str:
    """The amount or level an event is about, in words ("200 g", "A bit left")."""
    if event.level:
        return level_label(Level(event.level))
    if event.amount is None:
        return ""
    if event.unit == "portion":
        return format_portions(event.amount)
    measure = UNIT_MEASURE.get(event.unit, MeasureType.COUNT)
    return format_quantity(measure, event.amount, None)


RECENT_FOODS = 8


def recent_foods(household: Household, limit: int = RECENT_FOODS) -> list[Food]:
    """The foods the household added most recently (each once, newest first)."""
    seen: dict[int, Food] = {}
    events = (
        StockEvent.objects.filter(household=household, kind=EventKind.SHOPPED, food__isnull=False)
        .select_related("food")
        .order_by("-created_at", "-id")[: limit * 10]
    )
    for event in events:
        food = event.food
        if food is not None and not food.always_available and food.pk not in seen:
            seen[food.pk] = food
        if len(seen) == limit:
            break
    return list(seen.values())


def history_rows(household: Household, limit: int = DEFAULT_HISTORY_LIMIT) -> list[EventRow]:
    return [EventRow(event, describe_event(event)) for event in recent_events(household, limit)]
