"""What the plan lacks: food that stock does not cover, and tools the household does not own.

The check is a running balance over the plan in the order items were added: each item takes from
the household's stock in turn, so two items needing the same flour cannot both count the same bag.
Nothing is reserved; this is a projection, shown on the plan and read by the grocery list.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from catalog.measures import Level, MeasureType
from catalog.models import Food
from households.models import Household
from inventory.defaults import format_quantity, level_label
from inventory.models import StockItem
from plans.models import Kind, PlanEntry, Status
from recipes import queries as recipe_queries
from recipes.models import Recipe, RecipeIngredient
from recipes.queries import ToolView
from recipes.scaling import scale_amount

ZERO = Decimal(0)
PLANNED_KINDS = (Kind.COOK, Kind.PREP)


@dataclass(frozen=True)
class Need:
    """One food an item needs. ``amount`` is None for a food measured by level."""

    key: str
    label: str
    amount: Decimal | None
    measure: MeasureType
    unit: str
    food: Food | None = None


@dataclass(frozen=True)
class Stock:
    """What the household holds: amounts per food, and the level foods not yet out."""

    amounts: Mapping[str, Decimal]
    levels_available: frozenset[str]


@dataclass(frozen=True)
class Shortage:
    """A food the plan needs more of than stock holds. ``missing`` is None for a level."""

    label: str
    missing: Decimal | None
    text: str
    food: Food | None = None


@dataclass(frozen=True)
class Coverage:
    """What one planned item lacks."""

    short: tuple[Shortage, ...]
    missing_tools: tuple[str, ...]
    missing_tool_views: tuple[ToolView, ...] = ()
    from_plan: tuple[FromPlan, ...] = ()


@dataclass(frozen=True)
class Output:
    """Food a planned meal prep will make: ``amount`` of the food ``key``, for ``title``."""

    producer: int
    key: str
    amount: Decimal
    title: str


@dataclass
class _Slot:
    """What is left of one planned output while the plan is walked."""

    output: Output
    free: Decimal


@dataclass(frozen=True)
class FromPlan:
    """A need covered by food another planned item will make."""

    label: str
    text: str
    producer: str


def balance(
    items: Sequence[tuple[int, Sequence[Need]]], stock: Stock, outputs: Sequence[Output] = ()
) -> dict[int, tuple[Shortage, ...]]:
    """Walk the items in order, taking from stock; report what each could not get."""
    return {item_id: found[0] for item_id, found in walk(items, stock, outputs).items()}


def walk(
    items: Sequence[tuple[int, Sequence[Need]]], stock: Stock, outputs: Sequence[Output] = ()
) -> dict[int, tuple[tuple[Shortage, ...], tuple[FromPlan, ...]]]:
    """Like ``balance``, and also say what planned output covered.

    Stock is taken first, then the food other planned items will make (never an item's own).
    """
    left = dict(stock.amounts)
    pool = [_Slot(output, output.amount) for output in outputs]
    result: dict[int, tuple[tuple[Shortage, ...], tuple[FromPlan, ...]]] = {}
    for item_id, needs in items:
        shortages: list[Shortage] = []
        planned: list[FromPlan] = []
        for need in needs:
            if need.amount is None:  # a level food: only "out" or absent counts as short
                if need.key not in stock.levels_available:
                    shortages.append(_shortage(need, None, level_label(Level.OUT)))
                continue
            have = left.get(need.key, ZERO)
            taken = min(have, need.amount)
            left[need.key] = have - taken
            missing = need.amount - taken
            for slot in pool:
                if missing <= ZERO:
                    break
                if slot.output.key != need.key or slot.output.producer == item_id:
                    continue
                used = min(slot.free, missing)
                if used <= ZERO:
                    continue
                slot.free -= used
                missing -= used
                planned.append(
                    FromPlan(
                        need.label, format_quantity(need.measure, used, None), slot.output.title
                    )
                )
            if missing > ZERO:
                shortages.append(
                    _shortage(need, missing, format_quantity(need.measure, missing, None))
                )
        result[item_id] = (tuple(shortages), tuple(planned))
    return result


def _shortage(need: Need, missing: Decimal | None, text: str) -> Shortage:
    return Shortage(need.label, missing, text, need.food)


def stock_key(food_id: int) -> str:
    """The key of a food in stock totals, plan needs and the grocery list."""
    return f"f:{food_id}"


def stock_of(household: Household) -> Stock:
    amounts: dict[str, Decimal] = {}
    levels: set[str] = set()
    lines = StockItem.objects.filter(household=household)
    for food_id, amount, level in lines.values_list("food_id", "amount", "level"):
        key = stock_key(food_id)
        if amount is not None:
            amounts[key] = amounts.get(key, ZERO) + amount
        elif level and level != Level.OUT:
            levels.add(key)
    return Stock(MappingProxyType(amounts), frozenset(levels))


def _needs_of(entry: PlanEntry, lines: Sequence[RecipeIngredient]) -> list[Need]:
    if entry.recipe is None:
        return []
    return needs_of(entry.recipe, entry.servings, lines)


def needs_of(recipe: Recipe, servings: int, lines: Sequence[RecipeIngredient]) -> list[Need]:
    """What a recipe needs for ``servings`` portions, line by line (always-available left out)."""
    needs: list[Need] = []
    for line in lines:
        item = line.food
        if item.always_available:
            continue
        measure = MeasureType(item.measure_type)
        label = item.display_name
        amount = None
        if measure is not MeasureType.LEVEL:
            if line.quantity is None:
                continue
            amount = scale_amount(line.quantity, recipe.servings, servings)
        needs.append(
            Need(
                stock_key(line.food_id),
                label,
                amount,
                measure,
                item.unit,
                item,
            )
        )
    return needs


def lines_of(recipes: Sequence[Recipe]) -> dict[int, list[RecipeIngredient]]:
    """The food lines of each recipe, in order, in one query."""
    lines: dict[int, list[RecipeIngredient]] = {recipe.pk: [] for recipe in recipes}
    if recipes:
        found = RecipeIngredient.objects.filter(recipe__in=recipes).select_related("food")
        for line in found.order_by("position"):
            lines[line.recipe_id].append(line)
    return lines


def plan_needs(entries: Sequence[PlanEntry]) -> dict[str, Decimal | None]:
    """Everything the planned cook and prep items need, per food (None: a level item)."""
    pairs = [
        (entry, entry.recipe)
        for entry in entries
        if entry.status == Status.PLANNED and entry.kind in PLANNED_KINDS and entry.recipe
    ]
    lines = lines_of(list({recipe.pk: recipe for _, recipe in pairs}.values()))
    totals: dict[str, Decimal | None] = {}
    for entry, recipe in pairs:
        for need in needs_of(recipe, entry.servings, lines.get(recipe.pk, [])):
            if need.amount is None:
                totals[need.key] = None
            else:
                totals[need.key] = (totals.get(need.key) or ZERO) + need.amount
    return totals


def planned_outputs(entries: Sequence[PlanEntry]) -> list[Output]:
    """The food the planned meal prep items will make (a plain cook keeps none of it)."""
    return [
        Output(
            entry.pk,
            stock_key(entry.recipe.output_food_id),
            scale_amount(entry.recipe.output_amount, entry.recipe.servings, entry.servings),
            entry.title,
        )
        for entry in entries
        if entry.status == Status.PLANNED and entry.kind == Kind.PREP and entry.recipe is not None
    ]


def coverage(household: Household, entries: Sequence[PlanEntry]) -> dict[int, Coverage]:
    """What each planned cook or prep item lacks. Pass entries with ``recipe`` already loaded.

    A fixed number of queries (stock, recipe lines, tools), however many items there are.
    """
    planned = [
        entry for entry in entries if entry.status == Status.PLANNED and entry.kind in PLANNED_KINDS
    ]
    recipes = {entry.recipe.pk: entry.recipe for entry in planned if entry.recipe is not None}
    lines = lines_of(list(recipes.values()))
    tools = recipe_queries.tool_status(household, list(recipes.values())) if recipes else {}
    ordered = sorted(planned, key=lambda entry: entry.pk)
    shortages = walk(
        [
            (entry.pk, _needs_of(entry, lines.get(entry.recipe.pk, []) if entry.recipe else []))
            for entry in ordered
        ],
        stock_of(household),
        planned_outputs(ordered),
    )
    result: dict[int, Coverage] = {}
    for entry in ordered:
        views = tools.get(entry.recipe.pk, ()) if entry.recipe is not None else ()
        lacking = tuple(view for view in views if view.required and not view.owned)
        missing_tools = tuple(view.label for view in lacking)
        result[entry.pk] = Coverage(
            *shortages[entry.pk][:1], missing_tools, lacking, shortages[entry.pk][1]
        )
    return result
