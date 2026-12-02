"""What the plan lacks: ingredients that stock does not cover, and tools the household does not own.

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
from catalog.models import Ingredient
from households.models import Household
from inventory.defaults import format_quantity, level_label
from inventory.models import CustomIngredient, StockItem, StockKind
from plans.models import Kind, PlanEntry, Status
from recipes import queries as recipe_queries
from recipes.models import Recipe, RecipeIngredient
from recipes.queries import ToolView
from recipes.scaling import scale_amount

ZERO = Decimal(0)
PLANNED_KINDS = (Kind.COOK, Kind.PREP)


@dataclass(frozen=True)
class Need:
    """One ingredient an item needs. ``amount`` is None for an ingredient measured by level."""

    key: str
    label: str
    amount: Decimal | None
    measure: MeasureType
    unit: str
    ingredient: Ingredient | None = None
    custom_ingredient: CustomIngredient | None = None


@dataclass(frozen=True)
class Stock:
    """What the household holds: amounts per ingredient, and the level ingredients not yet out."""

    amounts: Mapping[str, Decimal]
    levels_available: frozenset[str]


@dataclass(frozen=True)
class Shortage:
    """An ingredient the plan needs more of than stock holds. ``missing`` is None for a level."""

    label: str
    missing: Decimal | None
    text: str
    ingredient: Ingredient | None = None
    custom_ingredient: CustomIngredient | None = None


@dataclass(frozen=True)
class Coverage:
    """What one planned item lacks."""

    short: tuple[Shortage, ...]
    missing_tools: tuple[str, ...]
    missing_tool_views: tuple[ToolView, ...] = ()


def balance(
    items: Sequence[tuple[int, Sequence[Need]]], stock: Stock
) -> dict[int, tuple[Shortage, ...]]:
    """Walk the items in order, taking from stock; report what each could not get."""
    left = dict(stock.amounts)
    result: dict[int, tuple[Shortage, ...]] = {}
    for item_id, needs in items:
        shortages: list[Shortage] = []
        for need in needs:
            if need.amount is None:  # a level ingredient: only "out" or absent counts as short
                if need.key not in stock.levels_available:
                    shortages.append(_shortage(need, None, level_label(Level.OUT)))
                continue
            have = left.get(need.key, ZERO)
            if have >= need.amount:
                left[need.key] = have - need.amount
                continue
            left[need.key] = ZERO
            missing = need.amount - have
            shortages.append(_shortage(need, missing, format_quantity(need.measure, missing, None)))
        result[item_id] = tuple(shortages)
    return result


def _shortage(need: Need, missing: Decimal | None, text: str) -> Shortage:
    return Shortage(need.label, missing, text, need.ingredient, need.custom_ingredient)


def stock_key(ingredient_id: int | None, custom_id: int | None) -> str:
    return f"i:{ingredient_id}" if ingredient_id is not None else f"c:{custom_id}"


def stock_of(household: Household) -> Stock:
    amounts: dict[str, Decimal] = {}
    levels: set[str] = set()
    lines = StockItem.objects.filter(household=household, kind=StockKind.INGREDIENT)
    for ingredient_id, custom_id, amount, level in lines.values_list(
        "ingredient_id", "custom_ingredient_id", "amount", "level"
    ):
        key = stock_key(ingredient_id, custom_id)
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
        item: Ingredient | CustomIngredient | None = line.ingredient or line.custom_ingredient
        if item is None or (isinstance(item, Ingredient) and item.always_available):
            continue
        measure = MeasureType(item.measure_type)
        label = item.display_name if isinstance(item, Ingredient) else item.name
        amount = None
        if measure is not MeasureType.LEVEL:
            if line.quantity is None:
                continue
            amount = scale_amount(line.quantity, recipe.servings, servings)
        needs.append(
            Need(
                stock_key(line.ingredient_id, line.custom_ingredient_id),
                label,
                amount,
                measure,
                item.unit,
                item if isinstance(item, Ingredient) else None,
                item if isinstance(item, CustomIngredient) else None,
            )
        )
    return needs


def lines_of(recipes: Sequence[Recipe]) -> dict[int, list[RecipeIngredient]]:
    """The ingredient lines of each recipe, in order, in one query."""
    lines: dict[int, list[RecipeIngredient]] = {recipe.pk: [] for recipe in recipes}
    if recipes:
        found = RecipeIngredient.objects.filter(recipe__in=recipes).select_related(
            "ingredient", "custom_ingredient"
        )
        for line in found.order_by("position"):
            lines[line.recipe_id].append(line)
    return lines


def plan_needs(entries: Sequence[PlanEntry]) -> dict[str, Decimal | None]:
    """Everything the planned cook and prep items need, per ingredient (None: a level item)."""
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
    shortages = balance(
        [
            (entry.pk, _needs_of(entry, lines.get(entry.recipe.pk, []) if entry.recipe else []))
            for entry in ordered
        ],
        stock_of(household),
    )
    result: dict[int, Coverage] = {}
    for entry in ordered:
        views = tools.get(entry.recipe.pk, ()) if entry.recipe is not None else ()
        lacking = tuple(view for view in views if view.required and not view.owned)
        missing_tools = tuple(view.label for view in lacking)
        result[entry.pk] = Coverage(shortages[entry.pk], missing_tools, lacking)
    return result
