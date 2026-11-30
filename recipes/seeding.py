"""Load catalog recipes from the four recipe files, after ingredients and tools.

Each recipe is created whole, in its own transaction, and only if every ingredient and tool it
names exists. A recipe whose key already exists is never overwritten; its lines are only added
for kinds (ingredients, steps, tools) it has none of yet. Running twice changes nothing.
"""

import logging

from django.db import transaction
from django.utils.translation import gettext as _

from catalog.csv_io import RowError
from catalog.github_source import CatalogSource
from catalog.measures import MeasureType
from catalog.models import Ingredient, Tool
from catalog.seeding import DatasetReport
from recipes.csv_io import (
    LINES_FILE,
    RECIPES_FILE,
    STEPS_FILE,
    TOOLS_FILE,
    RecipeData,
    parse_recipe_files,
)
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool

logger = logging.getLogger(__name__)


def _problems(
    data: RecipeData, ingredients: dict[str, Ingredient], tools: dict[str, Tool]
) -> list[RowError]:
    """What stops this recipe from being stored: unknown keys, or amounts that do not fit."""
    problems: list[RowError] = []
    for line in data.ingredients:
        ingredient = ingredients.get(line.ingredient_key)
        if ingredient is None:
            message = _("Unknown ingredient: %(key)s") % {"key": line.ingredient_key}
            problems.append(RowError(line.line, f"{LINES_FILE}:ingredient_key", message))
        elif ingredient.measure_type == MeasureType.LEVEL:
            if line.quantity is not None:
                message = _("%(key)s is measured by level, so it has no amount.") % {
                    "key": line.ingredient_key
                }
                problems.append(RowError(line.line, f"{LINES_FILE}:quantity", message))
        elif line.quantity is None or line.quantity <= 0:
            message = _("%(key)s needs an amount in %(unit)s.") % {
                "key": line.ingredient_key,
                "unit": ingredient.unit,
            }
            problems.append(RowError(line.line, f"{LINES_FILE}:quantity", message))
    for tool in data.tools:
        if tool.tool_key not in tools:
            message = _("Unknown tool: %(key)s") % {"key": tool.tool_key}
            problems.append(RowError(tool.line, f"{TOOLS_FILE}:tool_key", message))
    return problems


@transaction.atomic
def _store(data: RecipeData, ingredients: dict[str, Ingredient], tools: dict[str, Tool]) -> bool:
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
        )
    if not recipe.ingredients.exists():
        RecipeIngredient.objects.bulk_create(
            RecipeIngredient(
                recipe=recipe,
                position=line.position,
                ingredient=ingredients[line.ingredient_key],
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
    ingredients = {item.key: item for item in Ingredient.objects.all()}
    tools = {item.key: item for item in Tool.objects.all()}
    errors = list(parsed.errors)
    added = existing = 0
    for data in parsed.recipes:
        problems = _problems(data, ingredients, tools)
        if problems:
            errors.extend(problems)
            continue
        if _store(data, ingredients, tools):
            added += 1
        else:
            existing += 1
    logger.info("recipes seeded", extra={"added": added, "invalid": len(errors)})
    return DatasetReport("recipes", added, existing, tuple(errors))
