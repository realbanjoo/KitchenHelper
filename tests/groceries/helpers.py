"""Small builders shared by the grocery tests."""

from datetime import date
from decimal import Decimal
from typing import Any

from inventory import services as inventory_services
from plans.models import Kind, PlanEntry
from recipes import services as recipe_services
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput, ToolInput

D = Decimal


def recipe(
    actor: Any,
    household: Any,
    name: str,
    lines: tuple[IngredientInput, ...],
    tools: tuple[ToolInput, ...] = (),
    servings: int = 4,
) -> Recipe:
    data = RecipeInput(name, servings, None, None, None, lines, (), tools)
    return recipe_services.create_recipe(actor=actor, household=household, data=data)


def plan(household: Any, recipe_: Recipe | None, servings: int = 4, **fields: Any) -> PlanEntry:
    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.COOK,
        "recipe": recipe_,
        "title": recipe_.name_en if recipe_ else "Meal",
        "servings": servings,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)


def stock(actor: Any, household: Any, ingredient: Any, amount: str, **extra: Any) -> None:
    values: dict[str, Any] = {
        "actor": actor,
        "household": household,
        "ingredient": ingredient,
        "amount": D(amount),
        "level": None,
        "location": "pantry",
        "expiry_date": date(2027, 1, 1),
    }
    values.update(extra)
    inventory_services.add_stock(**values)
