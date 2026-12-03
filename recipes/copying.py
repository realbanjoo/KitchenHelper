"""Copy a recipe into a household: the catalog's or one of its own."""

import logging

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import translation
from django.utils.translation import gettext as _

from accounts.models import User
from core.i18n import pick_name
from households.models import Household
from households.services import require_member_or_admin
from recipes.errors import InvalidRecipeError, LimitReachedError, RecipeNotFoundError
from recipes.inputs import MAX_NAME_LENGTH
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool
from recipes.validation import ensure_room

logger = logging.getLogger(__name__)


def _copy_name(household: Household, name: str) -> str:
    word = _("copy")
    for attempt in range(1, 1000):
        suffix = f" ({word})" if attempt == 1 else f" ({word} {attempt})"
        candidate = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if not Recipe.objects.filter(household=household, name_en__iexact=candidate).exists():
            return candidate
    raise LimitReachedError(_("You have as many recipes as are allowed."))


COPY_ATTEMPTS = 3


def _create_copy(household: Household, source: Recipe, language: str | None) -> Recipe:
    """Create the empty copy; if a double tap took the name a moment ago, pick the next one."""
    for _attempt in range(COPY_ATTEMPTS):
        try:
            with transaction.atomic():
                return Recipe.objects.create(
                    household=household,
                    name_en=_copy_name(household, source.name_for(language)),
                    servings=source.servings,
                    prep_minutes=source.prep_minutes,
                    cook_minutes=source.cook_minutes,
                    keeps_days=source.keeps_days,
                    output_food=source.output_food,
                    output_amount=source.output_amount,
                )
        except IntegrityError:
            continue
    raise InvalidRecipeError(_("Could not copy the recipe. Please try again."))


@transaction.atomic
def copy_to_household(*, actor: User, household: Household, recipe: Recipe) -> Recipe:
    """Copy a catalog recipe, or one of the household's own, into a new custom recipe.

    The copy is written in the language in use now (decision D4); the original is untouched.
    """
    require_member_or_admin(actor=actor, household=household)
    try:
        source = Recipe.objects.get(
            Q(household__isnull=True) | Q(household=household), pk=recipe.pk
        )
    except Recipe.DoesNotExist:
        raise RecipeNotFoundError(_("That recipe does not exist (any more).")) from None
    ensure_room(household)
    language = translation.get_language()
    copy = _create_copy(household, source, language)
    RecipeIngredient.objects.bulk_create(
        RecipeIngredient(
            recipe=copy,
            position=line.position,
            food_id=line.food_id,
            quantity=line.quantity,
            measure_quantity=line.measure_quantity,
            measure_en=pick_name(line.measure_en, line.measure_fr, language),
            note_en=pick_name(line.note_en, line.note_fr, language),
        )
        for line in source.ingredients.all()
    )
    RecipeStep.objects.bulk_create(
        RecipeStep(
            recipe=copy,
            position=step.position,
            text_en=pick_name(step.text_en, step.text_fr, language),
        )
        for step in source.steps.all()
    )
    RecipeTool.objects.bulk_create(
        RecipeTool(
            recipe=copy, tool_id=tool.tool_id, custom_name=tool.custom_name, required=tool.required
        )
        for tool in source.tools.all()
    )
    logger.info("recipe copied", extra={"household_id": str(household.pk), "recipe_id": copy.pk})
    return copy
