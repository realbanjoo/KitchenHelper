"""What the curation pages list: custom foods, recipes and tools, and who uses them."""

from dataclasses import dataclass, field
from typing import Any

from django.db.models import Count

from catalog.models import Food, Tool
from core.i18n import normalize
from curation.services import recipe_blockers
from recipes.models import Recipe


@dataclass
class CustomFoodGroup:
    """Custom foods that share a normalized name, across households."""

    name: str
    foods: list[Food] = field(default_factory=list)
    households: int = 0
    stock_lines: int = 0
    recipe_lines: int = 0

    @property
    def shared(self) -> bool:
        return len(self.foods) > 1


def custom_food_groups() -> list[CustomFoodGroup]:
    """Household foods grouped by normalized name, shared names first, then by name."""
    foods = (
        Food.objects.filter(household__isnull=False)
        .select_related("household")
        .annotate(
            stock_count=Count("stock_lines", distinct=True),
            line_count=Count("recipe_lines", distinct=True),
        )
    )
    groups: dict[str, CustomFoodGroup] = {}
    for food in foods:
        group = groups.setdefault(normalize(food.name_en), CustomFoodGroup(name=food.name_en))
        group.foods.append(food)
        group.stock_lines += food.stock_count
        group.recipe_lines += food.line_count
    for group in groups.values():
        group.households = len({food.household_id for food in group.foods})
    return sorted(groups.values(), key=lambda g: (not g.shared, normalize(g.name)))


def custom_recipes() -> list[dict[str, Any]]:
    """Household recipes with what keeps each from being promoted."""
    recipes = Recipe.objects.filter(household__isnull=False).select_related("household")
    return [
        {"recipe": recipe, "blockers": recipe_blockers(recipe)}
        for recipe in recipes.order_by("name_en")
    ]


def custom_tool_names() -> list[dict[str, Any]]:
    """Household tool names (any case) with how many households own and recipes use them."""
    names: dict[str, dict[str, Any]] = {}
    tools = Tool.objects.filter(household__isnull=False).annotate(
        n_owners=Count("owners", distinct=True), n_recipes=Count("recipe_lines", distinct=True)
    )
    for tool in tools:
        entry = names.setdefault(
            tool.name_key, {"name": tool.name_en or tool.name_fr, "owners": 0, "recipes": 0}
        )
        entry["owners"] += tool.n_owners
        entry["recipes"] += tool.n_recipes
    return sorted(names.values(), key=lambda entry: normalize(entry["name"]))
