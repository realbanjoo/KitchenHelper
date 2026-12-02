"""Builders shared by test modules: stock, recipes, plan entries and household foods."""

from datetime import date
from decimal import Decimal
from typing import Any

from catalog.models import Food
from inventory import services as inventory_services
from inventory.models import StockItem
from plans.models import Kind, PlanEntry
from recipes import services as recipe_services
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput, ToolInput


def add_stock(
    actor: Any, household: Any, food: Any, amount: str | None = "500", **extra: Any
) -> StockItem:
    """Put a food on the shelf through the service (the way a member does)."""
    values: dict[str, Any] = {
        "actor": actor,
        "household": household,
        "food": food,
        "amount": Decimal(amount) if amount is not None else None,
        "level": None,
        "location": "pantry",
        "expiry_date": date(2027, 1, 1),
    }
    values.update(extra)
    return inventory_services.add_stock(**values)


def make_recipe(
    actor: Any,
    household: Any,
    name: str,
    lines: tuple[IngredientInput, ...],
    tools: tuple[ToolInput, ...] = (),
    servings: int = 4,
) -> Recipe:
    data = RecipeInput(name, servings, None, None, None, lines, (), tools)
    return recipe_services.create_recipe(actor=actor, household=household, data=data)


def make_plan(household: Any, recipe: Recipe | None, servings: int = 4, **fields: Any) -> PlanEntry:
    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.COOK,
        "recipe": recipe,
        "title": recipe.name_en if recipe else "Meal",
        "servings": servings,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)


def household_food(household: Any, name: str = "Zaatar", **fields: Any) -> Food:
    """An unsaved food owned by a household (call ``save()`` or use ``saved_household_food``)."""
    values: dict[str, Any] = {
        "household": household,
        "name_en": name,
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
    }
    values.update(fields)
    return Food(**values)


def saved_household_food(household: Any, name: str = "Zaatar", **fields: Any) -> Food:
    food = household_food(household, name, **fields)
    food.save()
    return food
