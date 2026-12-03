"""Load catalog recipes from the four recipe files, after foods and tools.

Each recipe is created whole, in its own transaction, and only if every food and tool it
names exists. A recipe whose key already exists is never overwritten; its lines are only added
for kinds (ingredients, steps, tools) it has none of yet. Running twice changes nothing.
"""

import logging

from django.db import transaction
from django.utils.translation import gettext as _

from catalog.csv_io import RowError
from catalog.github_source import CatalogSource
from catalog.measures import MeasureType
from catalog.models import Food, Tool
from catalog.seeding import DatasetReport
from recipes.csv_base import LINES_FILE, RECIPES_FILE, STEPS_FILE, TOOLS_FILE, RecipeData
from recipes.csv_io import parse_recipe_files
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool

logger = logging.getLogger(__name__)


def _problems(data: RecipeData, foods: dict[str, Food], tools: dict[str, Tool]) -> list[RowError]:
    """What stops this recipe from being stored: unknown keys, or amounts that do not fit."""
    problems: list[RowError] = []
    for line in data.ingredients:
        food = foods.get(line.food_key)
        if food is None:
            message = _("Unknown food: %(key)s") % {"key": line.food_key}
            problems.append(RowError(line.line, f"{LINES_FILE}:food_key", message))
        elif food.measure_type == MeasureType.LEVEL:
            if line.quantity is not None:
                message = _("%(key)s is measured by level, so it has no amount.") % {
                    "key": line.food_key
                }
                problems.append(RowError(line.line, f"{LINES_FILE}:quantity", message))
        elif line.quantity is None or line.quantity <= 0:
            message = _("%(key)s needs an amount in %(unit)s.") % {
                "key": line.food_key,
                "unit": food.unit,
            }
            problems.append(RowError(line.line, f"{LINES_FILE}:quantity", message))
    output = foods.get(data.output_food_key)
    if output is None:
        message = _("Unknown food: %(key)s") % {"key": data.output_food_key}
        problems.append(RowError(data.line, f"{RECIPES_FILE}:output_food_key", message))
    elif output.measure_type == MeasureType.LEVEL or output.always_available:
        message = _("%(key)s cannot be made by a recipe (by level, or always at hand).") % {
            "key": data.output_food_key
        }
        problems.append(RowError(data.line, f"{RECIPES_FILE}:output_food_key", message))
    for tool in data.tools:
        if tool.tool_key not in tools:
            message = _("Unknown tool: %(key)s") % {"key": tool.tool_key}
            problems.append(RowError(tool.line, f"{TOOLS_FILE}:tool_key", message))
    return problems


@transaction.atomic
def _store(data: RecipeData, foods: dict[str, Food], tools: dict[str, Tool]) -> bool:
    """Create the recipe (True) or leave an existing one alone, filling only missing lines."""
    recipe = Recipe.objects.filter(key=data.key, household__isnull=True).first()
    created = recipe is None
    if recipe is None:
        recipe = Recipe.objects.create(
            key=data.key,
            name_en=data.name_en,
            name_fr=data.name_fr,
            servings=data.servings,
            prep_minutes=data.prep_minutes,
            cook_minutes=data.cook_minutes,
            keeps_days=data.keeps_days,
            output_food=foods[data.output_food_key],
            output_amount=data.output_amount,
        )
    if not recipe.ingredients.exists():
        RecipeIngredient.objects.bulk_create(
            RecipeIngredient(
                recipe=recipe,
                position=line.position,
                food=foods[line.food_key],
                quantity=line.quantity,
                measure_quantity=line.measure_quantity,
                measure_en=line.measure_en,
                measure_fr=line.measure_fr,
                note_en=line.note_en,
                note_fr=line.note_fr,
            )
            for line in data.ingredients
        )
    if not recipe.steps.exists():
        RecipeStep.objects.bulk_create(
            RecipeStep(
                recipe=recipe, position=step.position, text_en=step.text_en, text_fr=step.text_fr
            )
            for step in data.steps
        )
    if not recipe.tools.exists():
        RecipeTool.objects.bulk_create(
            RecipeTool(recipe=recipe, tool=tools[tool.tool_key], required=tool.required)
            for tool in data.tools
        )
    return created


def seed_recipes(source: CatalogSource) -> DatasetReport:
    """Load the recipes from ``source``. Raises the source's errors for an unusable file."""
    parsed = parse_recipe_files(
        recipes=source.fetch(RECIPES_FILE),
        ingredients=source.fetch(LINES_FILE),
        steps=source.fetch(STEPS_FILE),
        tools=source.fetch(TOOLS_FILE),
    )
    foods = {item.key: item for item in Food.objects.filter(household__isnull=True) if item.key}
    tools = {item.key: item for item in Tool.objects.filter(household__isnull=True) if item.key}
    errors = list(parsed.errors)
    added = existing = 0
    for data in parsed.recipes:
        problems = _problems(data, foods, tools)
        if problems:
            errors.extend(problems)
            continue
        if _store(data, foods, tools):
            added += 1
        else:
            existing += 1
    logger.info("recipes seeded", extra={"added": added, "invalid": len(errors)})
    return DatasetReport("recipes", added, existing, tuple(errors))
