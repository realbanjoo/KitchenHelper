"""The grocery list, worked out from the plan and the stock every time it is read.

Nothing is stored, so the list is always live: it is what the plan needs that stock does not
cover (merged across plan items), the food planned to buy, the level foods that are out, and
the required tools the household does not own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.utils import timezone

from catalog.measures import Level, MeasureType
from catalog.models import AISLE_ORDER, Aisle, Food
from core.i18n import normalize
from groceries.suggestions import suggest_purchase
from households.models import Household
from inventory.defaults import Suggestion, format_quantity
from inventory.models import StockItem
from plans import coverage as plan_coverage
from plans.coverage import stock_key
from plans.models import Kind, PlanEntry, Status


@dataclass(frozen=True)
class GroceryLine:
    """A food to buy. ``missing`` is None for a food measured by level."""

    key: str
    label: str
    item: Food
    missing: Decimal | None
    text: str
    needed_for: tuple[str, ...]
    suggestion: Suggestion

    @property
    def aisle(self) -> str:
        return self.item.aisle


@dataclass(frozen=True)
class ToolLine:
    """A required tool the household does not own. ``key`` is None for a custom tool."""

    label: str
    key: str | None
    needed_for: tuple[str, ...]

    @property
    def token(self) -> str:
        return self.key if self.key is not None else f"c:{normalize(self.label)}"


@dataclass(frozen=True)
class GroceryList:
    ingredients: tuple[GroceryLine, ...]
    running_out: tuple[GroceryLine, ...]
    tools: tuple[ToolLine, ...]
    plan_order: tuple[str, ...] = ()  # titles of the planned items, in the order they were added

    @property
    def is_empty(self) -> bool:
        return not (self.ingredients or self.running_out or self.tools)

    @property
    def signature(self) -> str:
        """What the list is made of, so a review form can tell the list changed meanwhile."""
        keys = sorted(
            f"{line.key}={line.missing if line.missing is not None else ''}"
            for line in (*self.ingredients, *self.running_out)
        )
        tools = sorted(tool.token for tool in self.tools)
        return f"{','.join(keys)}|{','.join(tools)}"


def _purchase(item: Food, missing: Decimal | None, day: date) -> Suggestion:
    return suggest_purchase(
        measure_type=MeasureType(item.measure_type),
        missing=missing,
        default_location=item.default_location,
        default_shelf_life_days=item.default_shelf_life_days,
        default_pack_size=item.default_pack_size,
        today=day,
    )


@dataclass
class _Merged:
    """A food's shortage added up over the plan items that lack it."""

    item: Food
    label: str
    missing: Decimal | None
    needed_for: list[str]


def _merge_shortages(
    entries: list[PlanEntry], covered: dict[int, plan_coverage.Coverage]
) -> dict[str, _Merged]:
    merged: dict[str, _Merged] = {}
    for entry in entries:
        if (
            entry.kind == Kind.BUY
            and entry.food is not None
            and entry.quantity is not None
            and entry.food.measure_type != MeasureType.LEVEL
            and not entry.food.always_available
        ):  # a food changed to level or always at hand since it was planned is not listed
            line = merged.setdefault(
                stock_key(entry.food.pk), _Merged(entry.food, entry.food.display_name, None, [])
            )
            line.missing = (line.missing or Decimal(0)) + entry.quantity
            if entry.title not in line.needed_for:
                line.needed_for.append(entry.title)
        found = covered.get(entry.pk)
        for shortage in found.short if found else ():
            item = shortage.food
            if item is None:
                continue
            key = stock_key(item.pk)
            line = merged.setdefault(key, _Merged(item, shortage.label, None, []))
            if shortage.missing is not None:
                line.missing = (line.missing or Decimal(0)) + shortage.missing
            if entry.title not in line.needed_for:
                line.needed_for.append(entry.title)
    return merged


def _running_out(household: Household, listed: set[str], day: date) -> list[GroceryLine]:
    """Level foods whose every lot is out, and that the plan does not already need."""
    lots = StockItem.objects.filter(household=household).exclude(level="").select_related("food")
    by_key: dict[str, list[StockItem]] = {}
    for lot in lots:
        by_key.setdefault(stock_key(lot.food_id), []).append(lot)
    lines = []
    for key, group in by_key.items():
        if key in listed or any(lot.level != Level.OUT for lot in group):
            continue
        item = group[0].food
        lines.append(
            GroceryLine(key, group[0].display_name, item, None, "", (), _purchase(item, None, day))
        )
    return lines


def _tools(entries: list[PlanEntry], covered: dict[int, plan_coverage.Coverage]) -> list[ToolLine]:
    needed: dict[str, tuple[str, str | None, list[str]]] = {}
    for entry in entries:
        found = covered.get(entry.pk)
        for view in found.missing_tool_views if found else ():
            token = view.key if view.key is not None else f"c:{normalize(view.label)}"
            _, _, titles = needed.setdefault(token, (view.label, view.key, []))
            if entry.title not in titles:
                titles.append(entry.title)
    return [ToolLine(label, key, tuple(titles)) for label, key, titles in needed.values()]


def grocery_list(household: Household, *, today: date | None = None) -> GroceryList:
    """What the household has to buy. A fixed number of queries, however big the plan is."""
    day = today if today is not None else timezone.localdate()
    entries = list(
        PlanEntry.objects.filter(household=household, status=Status.PLANNED).select_related(
            "recipe__output_food", "food"
        )
    )
    covered = plan_coverage.coverage(household, entries)
    merged = _merge_shortages(entries, covered)
    to_buy = [
        GroceryLine(
            key,
            line.label,
            line.item,
            line.missing,
            format_quantity(MeasureType(line.item.measure_type), line.missing, None)
            if line.missing is not None
            else "",
            tuple(line.needed_for),
            _purchase(line.item, line.missing, day),
        )
        for key, line in merged.items()
    ]
    running = _running_out(household, set(merged), day)
    return GroceryList(
        ingredients=tuple(sorted(to_buy, key=lambda line: normalize(line.label))),
        running_out=tuple(sorted(running, key=lambda line: normalize(line.label))),
        tools=tuple(sorted(_tools(entries, covered), key=lambda tool: normalize(tool.label))),
        plan_order=tuple(dict.fromkeys(entry.title for entry in entries)),
    )


# --- Grouping: how the list is laid out. It never changes what is on it. ---------------------


@dataclass(frozen=True)
class AisleGroup:
    aisle: str
    label: str
    lines: tuple[GroceryLine, ...]


@dataclass(frozen=True)
class RecipeGroup:
    title: str
    lines: tuple[GroceryLine, ...]
    tools: tuple[ToolLine, ...]


def by_aisle(grocery: GroceryList) -> tuple[AisleGroup, ...]:
    """The "to buy" lines grouped by aisle in shopping order, sorted by name inside each."""
    groups = []
    for aisle in AISLE_ORDER:
        # A value outside the list (never expected) is shown with "other" rather than dropped.
        lines = tuple(
            line
            for line in grocery.ingredients
            if line.aisle == aisle or (aisle == Aisle.OTHER and line.aisle not in AISLE_ORDER)
        )
        if lines:
            groups.append(AisleGroup(aisle, str(Aisle(aisle).label), lines))
    return tuple(groups)


def _first_title(needed_for: tuple[str, ...], order: tuple[str, ...]) -> str:
    return min(needed_for, key=lambda title: order.index(title) if title in order else len(order))


def by_recipe(grocery: GroceryList) -> tuple[RecipeGroup, ...]:
    """One group per planned item that has something to buy, in plan order.

    A food or tool needed by several items appears once, under the first of them.
    """
    order = grocery.plan_order
    lines: dict[str, list[GroceryLine]] = {}
    tools: dict[str, list[ToolLine]] = {}
    for line in grocery.ingredients:
        lines.setdefault(_first_title(line.needed_for, order), []).append(line)
    for tool in grocery.tools:
        tools.setdefault(_first_title(tool.needed_for, order), []).append(tool)
    titles = [title for title in order if title in lines or title in tools]
    return tuple(
        RecipeGroup(title, tuple(lines.get(title, ())), tuple(tools.get(title, ())))
        for title in titles
    )
