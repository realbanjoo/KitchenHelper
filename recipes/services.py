"""Recipe rules: creating, editing and deleting a household's custom recipes (copying is in
``recipes.copying``, name resolution and validation in ``recipes.validation``).

Catalog recipes are written by admins (and seeded); users never edit them. They copy one into
their household and change the copy. Every function checks access first and works in a
transaction, so a recipe is never saved half way.
"""

import logging

from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from accounts.models import User
from catalog import lookup
from catalog.models import Tool
from households.models import Household
from households.services import require_member_or_admin
from recipes.copying import copy_to_household
from recipes.errors import (
    InvalidRecipeError,
    RecipeNotFoundError,
)
from recipes.inputs import (
    IngredientInput,
    RecipeInput,
    ResolvedLine,
    ResolvedTool,
    StepInput,
    ToolInput,
)
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool
from recipes.validation import (
    Names,
    ensure_name_free,
    ensure_room,
    validated_header,
    validated_lines,
    validated_output,
    validated_steps,
    validated_tools,
)

logger = logging.getLogger(__name__)


# --- Saving ----------------------------------------------------------------------------------


def _write_lines(
    recipe: Recipe, lines: list[ResolvedLine], steps: list[str], tools: list[ResolvedTool]
) -> None:
    RecipeIngredient.objects.bulk_create(
        RecipeIngredient(
            recipe=recipe,
            position=position,
            food=line.food,
            quantity=line.amount,
            measure_quantity=line.measure_quantity,
            measure_en=line.measure_name,
            note_en=line.note,
        )
        for position, line in enumerate(lines, start=1)
    )
    RecipeStep.objects.bulk_create(
        RecipeStep(recipe=recipe, position=position, text_en=text)
        for position, text in enumerate(steps, start=1)
    )
    RecipeTool.objects.bulk_create(
        RecipeTool(recipe=recipe, tool=_tool_for(recipe, entry), required=entry.required)
        for entry in tools
    )


def _tool_for(recipe: Recipe, entry: ResolvedTool) -> Tool:
    """The tool of a line: the known one, or a new tool of the recipe's household."""
    if entry.tool is not None:
        return entry.tool
    tool = lookup.tool_named(recipe.household, entry.custom_name)
    if tool is None:
        tool = Tool.objects.create(household=recipe.household, name_en=entry.custom_name)
    return tool


def _locked(household: Household, recipe: Recipe) -> Recipe:
    """Re-read the recipe locked, and only if it is one of this household's own."""
    try:
        return Recipe.objects.select_for_update().get(pk=recipe.pk, household=household)
    except Recipe.DoesNotExist:
        raise RecipeNotFoundError(_("That recipe does not exist (any more).")) from None


@transaction.atomic
def create_recipe(*, actor: User, household: Household, data: RecipeInput) -> Recipe:
    """Create a custom recipe for the household."""
    require_member_or_admin(actor=actor, household=household)
    name = validated_header(data)
    names = Names(household)
    lines, steps, tools = (
        validated_lines(data, names),
        validated_steps(data),
        validated_tools(data, names),
    )
    ensure_room(household)
    ensure_name_free(household, name)
    output, output_amount = validated_output(
        actor=actor, household=household, data=data, name=name, names=names
    )
    try:
        with transaction.atomic():
            recipe = Recipe.objects.create(
                household=household,
                name_en=name,
                output_food=output,
                output_amount=output_amount,
                servings=data.servings,
                prep_minutes=data.prep_minutes,
                cook_minutes=data.cook_minutes,
                keeps_days=data.keeps_days,
            )
    except IntegrityError:
        raise InvalidRecipeError(_("You already have a recipe with this name.")) from None
    _write_lines(recipe, lines, steps, tools)
    logger.info("recipe created", extra={"household_id": str(household.pk), "recipe_id": recipe.pk})
    return recipe


@transaction.atomic
def update_recipe(
    *, actor: User, household: Household, recipe: Recipe, data: RecipeInput
) -> Recipe:
    """Replace a custom recipe's fields and lines. The recipe keeps its id."""
    require_member_or_admin(actor=actor, household=household)
    current = _locked(household, recipe)
    name = validated_header(data)
    names = Names(household)
    lines, steps, tools = (
        validated_lines(data, names),
        validated_steps(data),
        validated_tools(data, names),
    )
    ensure_name_free(household, name, exclude=current)
    output, output_amount = validated_output(
        actor=actor, household=household, data=data, name=name, names=names, current=current
    )
    current.output_food, current.output_amount = output, output_amount
    current.name_en, current.servings = name, data.servings
    current.prep_minutes, current.cook_minutes, current.keeps_days = (
        data.prep_minutes,
        data.cook_minutes,
        data.keeps_days,
    )
    try:
        with transaction.atomic():
            current.save()
    except IntegrityError:
        raise InvalidRecipeError(_("You already have a recipe with this name.")) from None
    current.ingredients.all().delete()
    current.steps.all().delete()
    current.tools.all().delete()
    _write_lines(current, lines, steps, tools)
    logger.info(
        "recipe updated", extra={"household_id": str(household.pk), "recipe_id": current.pk}
    )
    return current


@transaction.atomic
def delete_recipe(*, actor: User, household: Household, recipe: Recipe) -> None:
    """Delete one of the household's custom recipes."""
    require_member_or_admin(actor=actor, household=household)
    current = _locked(household, recipe)
    current.delete()
    logger.info("recipe deleted", extra={"household_id": str(household.pk)})


__all__ = [
    "IngredientInput",
    "RecipeInput",
    "StepInput",
    "ToolInput",
    "copy_to_household",
    "create_recipe",
    "delete_recipe",
    "update_recipe",
]
