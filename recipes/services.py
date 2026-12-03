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
from catalog.models import Food, Tool, visible_foods
from core.i18n import normalize, pick_name
from households.models import Household
from households.services import require_member_or_admin
from inventory.services import dish_food
from recipes.errors import (
    InvalidRecipeError,
    LimitReachedError,
    RecipeNotFoundError,
    UnknownFoodError,
)
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool
from recipes.scaling import MAX_SERVINGS

logger = logging.getLogger(__name__)

# Server-side limits (decision D12): the HTML limits can be bypassed.
MAX_RECIPES = 500
MAX_FOOD_LINES = 80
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
    """One line as typed: the food's name, and an amount in its own unit."""

    food: str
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
    # What it makes. Empty: a household food named like the recipe, counted in portions, for the
    # servings. The amount is in the food's own unit, for the stated servings.
    output_food: str = ""
    output_amount: Decimal | None = None


@dataclass(frozen=True)
class _Line:
    food: Food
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


class Names:
    """Typed names to foods and tools (either language, no accents).

    Built once per request: it reads the catalog and the household's own foods once.
    """

    def __init__(self, household: Household) -> None:
        self.catalog: dict[str, Food] = {}
        self.own: dict[str, Food] = {}
        for food in Food.objects.filter(visible_foods(household)):
            target = self.catalog if food.is_catalog else self.own
            for name in (food.name_en, food.name_fr):
                if name:
                    target.setdefault(normalize(name), food)
        self.tools: dict[str, Tool] = {}
        for tool in Tool.objects.all():
            for name in (tool.name_en, tool.name_fr):
                self.tools.setdefault(normalize(name), tool)

    def food(self, text: str) -> Food:
        wanted = normalize(text)
        if not wanted:
            raise UnknownFoodError(_("Name a food."))
        found = self.catalog.get(wanted) or self.own.get(wanted)  # the catalog wins
        if found is None:
            raise UnknownFoodError(
                _(
                    "“%(name)s” is not in the food list. Pick one from the suggestions, "
                    "or add it as a food of your own first."
                )
                % {"name": text.strip()}
            )
        return found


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


def _validated_lines(data: RecipeInput, names: Names) -> list[_Line]:
    if len(data.ingredients) > MAX_FOOD_LINES:
        raise LimitReachedError(
            _("A recipe can have up to %(max)d food lines.") % {"max": MAX_FOOD_LINES}
        )
    lines: list[_Line] = []
    for number, entry in enumerate(data.ingredients, start=1):
        prefix = _("Food %(n)d: ") % {"n": number}
        try:
            item = names.food(entry.food)
        except UnknownFoodError as error:
            raise UnknownFoodError(prefix + str(error)) from error
        amount = _check_amount(
            entry.amount, MeasureType(item.measure_type), item.display_name, prefix
        )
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
                item,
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


def _validated_tools(data: RecipeInput, names: Names) -> list[_ToolLine]:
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


def _validated_output(
    *,
    actor: User,
    household: Household,
    data: RecipeInput,
    name: str,
    names: Names,
    current: Recipe | None = None,
) -> tuple[Food, Decimal]:
    """The food the recipe makes and the amount, or the default dish food (decision D10)."""
    text = data.output_food.strip()
    prefix = _("Makes: ")
    if not text:
        keeps = current is not None and current.output_food.household_id == household.pk
        if data.output_amount is not None:
            amount = data.output_amount
        elif keeps and current is not None:
            amount = current.output_amount
        else:
            amount = Decimal(data.servings)
        if keeps and current is not None:
            food = current.output_food  # keep the household food the recipe already makes
        else:
            food = dish_food(actor=actor, household=household, name=name)
        return food, _check_number(amount, prefix)
    try:
        food = names.food(text)
    except UnknownFoodError as error:
        raise UnknownFoodError(prefix + str(error)) from error
    if MeasureType(food.measure_type) is MeasureType.LEVEL or food.always_available:
        raise InvalidRecipeError(
            prefix + _("%(name)s cannot be made by a recipe.") % {"name": food.display_name}
        )
    if data.output_amount is None or data.output_amount <= 0:
        raise InvalidRecipeError(prefix + _("Give the amount made, above zero."))
    return food, _check_number(data.output_amount, prefix)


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
    require_member_or_admin(actor=actor, household=household)
    name = _validated_header(data)
    names = Names(household)
    lines, steps, tools = (
        _validated_lines(data, names),
        _validated_steps(data),
        _validated_tools(data, names),
    )
    _ensure_room(household)
    _ensure_name_free(household, name)
    output, output_amount = _validated_output(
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
    name = _validated_header(data)
    names = Names(household)
    lines, steps, tools = (
        _validated_lines(data, names),
        _validated_steps(data),
        _validated_tools(data, names),
    )
    _ensure_name_free(household, name, exclude=current)
    output, output_amount = _validated_output(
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
    _ensure_room(household)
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
