"""Recipe rules: resolving typed names, validating lines, and creating, editing, deleting and
copying a household's custom recipes.

Catalog recipes are written by admins (and seeded); users never edit them. They copy one into
their household and change the copy. Every function checks access first and works in a
transaction, so a recipe is never saved half way.
"""

import logging
from dataclasses import dataclass, replace
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import translation
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import MeasureType
from catalog.models import Ingredient, Tool
from core.i18n import pick_name
from households.models import Household
from inventory.models import CustomIngredient
from inventory.search import normalize
from inventory.services import check_access
from recipes.errors import (
    InvalidRecipeError,
    LimitReachedError,
    RecipeNotFoundError,
    UnknownIngredientError,
)
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool
from recipes.scaling import MAX_SERVINGS

logger = logging.getLogger(__name__)

# Server-side limits (decision D12): the HTML limits can be bypassed.
MAX_RECIPES = 500
MAX_INGREDIENT_LINES = 80
MAX_STEPS = 80
MAX_TOOL_LINES = 30
MAX_NAME_LENGTH = 120
MAX_STEP_TEXT = 1000
MAX_NOTE_LENGTH = 200
MAX_MEASURE_LENGTH = 60
MAX_MINUTES = 1440
MAX_KEEPS_DAYS = 365
MAX_AMOUNT = Decimal(10**7)
MAX_DECIMAL_PLACES = 3


@dataclass(frozen=True)
class IngredientInput:
    """One ingredient line as typed: the ingredient's name, and an amount in its own unit."""

    ingredient: str
    amount: Decimal | None
    measure_quantity: Decimal | None = None
    measure_name: str = ""
    note: str = ""


@dataclass(frozen=True)
class StepInput:
    text: str


@dataclass(frozen=True)
class ToolInput:
    tool: str
    required: bool = True


@dataclass(frozen=True)
class RecipeInput:
    """Everything the user entered for one custom recipe."""

    name: str
    servings: int
    prep_minutes: int | None
    cook_minutes: int | None
    keeps_days: int | None
    ingredients: tuple[IngredientInput, ...]
    steps: tuple[StepInput, ...]
    tools: tuple[ToolInput, ...]


@dataclass(frozen=True)
class _Line:
    ingredient: Ingredient | None
    custom: CustomIngredient | None
    amount: Decimal | None
    measure_quantity: Decimal | None
    measure_name: str
    note: str


@dataclass(frozen=True)
class _ToolLine:
    tool: Tool | None
    custom_name: str
    required: bool


# --- Resolving typed names -------------------------------------------------------------------


class _Names:
    """Typed names to catalog or household items. Built once per request."""

    def __init__(self, household: Household) -> None:
        self.ingredients: dict[str, Ingredient] = {}
        for ingredient in Ingredient.objects.all():
            for name in (ingredient.name_en, ingredient.name_fr):
                self.ingredients.setdefault(normalize(name), ingredient)
        self.custom = {
            normalize(item.name): item
            for item in CustomIngredient.objects.filter(household=household)
        }
        self.tools: dict[str, Tool] = {}
        for tool in Tool.objects.all():
            for name in (tool.name_en, tool.name_fr):
                self.tools.setdefault(normalize(name), tool)

    def ingredient(self, text: str) -> Ingredient | CustomIngredient:
        wanted = normalize(text)
        if not wanted:
            raise UnknownIngredientError(_("Name an ingredient."))
        found = self.ingredients.get(wanted) or self.custom.get(wanted)  # the catalog wins
        if found is None:
            raise UnknownIngredientError(
                _(
                    "“%(name)s” is not in the ingredient list. Pick one from the suggestions, "
                    "or add it as a custom item first."
                )
                % {"name": text.strip()}
            )
        return found


def resolve_ingredient(household: Household, text: str) -> Ingredient | CustomIngredient:
    """The catalog or household ingredient a typed name means (either language, no accents)."""
    return _Names(household).ingredient(text)


# --- Validation ------------------------------------------------------------------------------


def _bounded_text(text: str, *, limit: int, prefix: str = "") -> str:
    cleaned = text.strip()
    if len(cleaned) > limit:
        raise InvalidRecipeError(prefix + _("Keep it under %(max)d characters.") % {"max": limit})
    return cleaned


def _check_amount(
    amount: Decimal | None, measure: MeasureType, label: str, prefix: str
) -> Decimal | None:
    if measure is MeasureType.LEVEL:
        if amount is not None:
            raise InvalidRecipeError(
                prefix + _("%(name)s is measured by feel, so it has no amount.") % {"name": label}
            )
        return None
    if amount is None or amount <= 0:
        raise InvalidRecipeError(
            prefix + _("%(name)s needs an amount greater than zero.") % {"name": label}
        )
    return _check_number(amount, prefix)


def _check_number(value: Decimal, prefix: str) -> Decimal:
    exponent = value.normalize().as_tuple().exponent
    too_precise = isinstance(exponent, int) and exponent < -MAX_DECIMAL_PLACES
    if not value.is_finite() or value >= MAX_AMOUNT or too_precise:
        raise InvalidRecipeError(
            prefix + _("Use a number below 10 million with at most 3 decimals.")
        )
    return value


def _validated_lines(data: RecipeInput, names: _Names) -> list[_Line]:
    if len(data.ingredients) > MAX_INGREDIENT_LINES:
        raise LimitReachedError(
            _("A recipe can have up to %(max)d ingredient lines.") % {"max": MAX_INGREDIENT_LINES}
        )
    lines: list[_Line] = []
    for number, entry in enumerate(data.ingredients, start=1):
        prefix = _("Ingredient %(n)d: ") % {"n": number}
        try:
            item = names.ingredient(entry.ingredient)
        except UnknownIngredientError as error:
            raise UnknownIngredientError(prefix + str(error)) from error
        label = item.display_name if isinstance(item, Ingredient) else item.name
        amount = _check_amount(entry.amount, MeasureType(item.measure_type), label, prefix)
        measure_name = _bounded_text(entry.measure_name, limit=MAX_MEASURE_LENGTH, prefix=prefix)
        measure_quantity = entry.measure_quantity
        if (measure_quantity is None) != (not measure_name):
            raise InvalidRecipeError(
                prefix
                + _("A display measure needs both an amount and a name (for example 3 pots).")
            )
        if measure_quantity is not None:
            if measure_quantity <= 0:
                raise InvalidRecipeError(
                    prefix + _("The measure amount must be greater than zero.")
                )
            measure_quantity = _check_number(measure_quantity, prefix)
        note = _bounded_text(entry.note, limit=MAX_NOTE_LENGTH, prefix=prefix)
        lines.append(
            _Line(
                item if isinstance(item, Ingredient) else None,
                item if isinstance(item, CustomIngredient) else None,
                amount,
                measure_quantity,
                measure_name,
                note,
            )
        )
    return lines


def _validated_steps(data: RecipeInput) -> list[str]:
    if len(data.steps) > MAX_STEPS:
        raise LimitReachedError(_("A recipe can have up to %(max)d steps.") % {"max": MAX_STEPS})
    texts: list[str] = []
    for number, step in enumerate(data.steps, start=1):
        prefix = _("Step %(n)d: ") % {"n": number}
        text = _bounded_text(step.text, limit=MAX_STEP_TEXT, prefix=prefix)
        if not text:
            raise InvalidRecipeError(prefix + _("Write the step or remove it."))
        texts.append(text)
    return texts


def _tool_key(line: _ToolLine) -> str:
    if line.tool is not None:
        return f"tool:{line.tool.pk}"
    return f"name:{normalize(line.custom_name)}"


def _validated_tools(data: RecipeInput, names: _Names) -> list[_ToolLine]:
    if len(data.tools) > MAX_TOOL_LINES:
        raise LimitReachedError(
            _("A recipe can have up to %(max)d tools.") % {"max": MAX_TOOL_LINES}
        )
    found: list[_ToolLine] = []
    seen: set[str] = set()
    for number, entry in enumerate(data.tools, start=1):
        prefix = _("Tool %(n)d: ") % {"n": number}
        text = _bounded_text(entry.tool, limit=MAX_NAME_LENGTH, prefix=prefix)
        if not text:
            raise InvalidRecipeError(prefix + _("Name the tool or remove it."))
        tool = names.tools.get(normalize(text))
        key = f"tool:{tool.pk}" if tool is not None else f"name:{normalize(text)}"
        if key in seen:
            # The same tool twice is just one tool, and needed if either row says so.
            if entry.required:
                index = next(i for i, line in enumerate(found) if _tool_key(line) == key)
                found[index] = replace(found[index], required=True)
            continue
        seen.add(key)
        found.append(_ToolLine(tool, "" if tool is not None else text, entry.required))
    return found


def _validated_header(data: RecipeInput) -> str:
    name = _bounded_text(data.name, limit=MAX_NAME_LENGTH)
    if not name:
        raise InvalidRecipeError(_("Give the recipe a name."))
    if not 1 <= data.servings <= MAX_SERVINGS:
        raise InvalidRecipeError(
            _("The number of servings must be between 1 and %(max)d.") % {"max": MAX_SERVINGS}
        )
    for value, high in (
        (data.prep_minutes, MAX_MINUTES),
        (data.cook_minutes, MAX_MINUTES),
        (data.keeps_days, MAX_KEEPS_DAYS),
    ):
        if value is not None and not 0 <= value <= high:
            raise InvalidRecipeError(
                _("Times and days must be between 0 and %(max)d.") % {"max": high}
            )
    return name


def _ensure_name_free(household: Household, name: str, *, exclude: Recipe | None = None) -> None:
    taken = Recipe.objects.filter(household=household, name_en__iexact=name)
    if exclude is not None:
        taken = taken.exclude(pk=exclude.pk)
    if taken.exists():
        raise InvalidRecipeError(_("You already have a recipe with this name."))


def _ensure_room(household: Household) -> None:
    if Recipe.objects.filter(household=household).count() >= MAX_RECIPES:
        raise LimitReachedError(_("You have as many recipes as are allowed."))


# --- Saving ----------------------------------------------------------------------------------


def _write_lines(
    recipe: Recipe, lines: list[_Line], steps: list[str], tools: list[_ToolLine]
) -> None:
    RecipeIngredient.objects.bulk_create(
        RecipeIngredient(
            recipe=recipe,
            position=position,
            ingredient=line.ingredient,
            custom_ingredient=line.custom,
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
        RecipeTool(
            recipe=recipe, tool=entry.tool, custom_name=entry.custom_name, required=entry.required
        )
        for entry in tools
    )


def _locked(household: Household, recipe: Recipe) -> Recipe:
    """Re-read the recipe locked, and only if it is one of this household's own."""
    try:
        return Recipe.objects.select_for_update().get(pk=recipe.pk, household=household)
    except Recipe.DoesNotExist:
        raise RecipeNotFoundError(_("That recipe does not exist (any more).")) from None


@transaction.atomic
def create_recipe(*, actor: User, household: Household, data: RecipeInput) -> Recipe:
    """Create a custom recipe for the household."""
    check_access(actor=actor, household=household)
    name = _validated_header(data)
    names = _Names(household)
    lines, steps, tools = (
        _validated_lines(data, names),
        _validated_steps(data),
        _validated_tools(data, names),
    )
    _ensure_room(household)
    _ensure_name_free(household, name)
    try:
        with transaction.atomic():
            recipe = Recipe.objects.create(
                household=household,
                name_en=name,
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
    check_access(actor=actor, household=household)
    current = _locked(household, recipe)
    name = _validated_header(data)
    names = _Names(household)
    lines, steps, tools = (
        _validated_lines(data, names),
        _validated_steps(data),
        _validated_tools(data, names),
    )
    _ensure_name_free(household, name, exclude=current)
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
    check_access(actor=actor, household=household)
    current = _locked(household, recipe)
    current.delete()
    logger.info("recipe deleted", extra={"household_id": str(household.pk)})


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
                )
        except IntegrityError:
            continue
    raise InvalidRecipeError(_("Could not copy the recipe. Please try again."))


@transaction.atomic
def copy_to_household(*, actor: User, household: Household, recipe: Recipe) -> Recipe:
    """Copy a catalog recipe, or one of the household's own, into a new custom recipe.

    The copy is written in the language in use now (decision D4); the original is untouched.
    """
    check_access(actor=actor, household=household)
    try:
        source = Recipe.objects.get(
            Q(household__isnull=True) | Q(household=household), pk=recipe.pk
        )
    except Recipe.DoesNotExist:
        raise RecipeNotFoundError(_("That recipe does not exist (any more).")) from None
    _ensure_room(household)
    language = translation.get_language()
    copy = _create_copy(household, source, language)
    RecipeIngredient.objects.bulk_create(
        RecipeIngredient(
            recipe=copy,
            position=line.position,
            ingredient_id=line.ingredient_id,
            custom_ingredient_id=line.custom_ingredient_id,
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
