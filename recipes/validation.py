"""Resolve typed names and validate a recipe before it is saved."""

from dataclasses import replace
from decimal import Decimal

from django.db.models import F
from django.utils.translation import gettext as _

from accounts.models import User
from catalog.measures import MeasureType
from catalog.models import Food, Tool, visible_foods, visible_tools
from core.i18n import normalize
from households.models import Household
from inventory.services import dish_food
from recipes.errors import InvalidRecipeError, LimitReachedError, UnknownFoodError
from recipes.inputs import (
    MAX_AMOUNT,
    MAX_DECIMAL_PLACES,
    MAX_FOOD_LINES,
    MAX_KEEPS_DAYS,
    MAX_MEASURE_LENGTH,
    MAX_MINUTES,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_RECIPES,
    MAX_STEP_TEXT,
    MAX_STEPS,
    MAX_TOOL_LINES,
    RecipeInput,
    ResolvedLine,
    ResolvedTool,
)
from recipes.models import Recipe
from recipes.scaling import MAX_SERVINGS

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
        for tool in Tool.objects.filter(visible_tools(household)).order_by(
            F("household").asc(nulls_first=True), "pk"
        ):  # the catalog's tools first
            for name in (tool.name_en, tool.name_fr):
                if name:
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


def validated_lines(data: RecipeInput, names: Names) -> list[ResolvedLine]:
    if len(data.ingredients) > MAX_FOOD_LINES:
        raise LimitReachedError(
            _("A recipe can have up to %(max)d food lines.") % {"max": MAX_FOOD_LINES}
        )
    lines: list[ResolvedLine] = []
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
            ResolvedLine(
                item,
                amount,
                measure_quantity,
                measure_name,
                note,
            )
        )
    return lines


def validated_steps(data: RecipeInput) -> list[str]:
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


def _tool_key(line: ResolvedTool) -> str:
    if line.tool is not None:
        return f"tool:{line.tool.pk}"
    return f"name:{normalize(line.custom_name)}"


def validated_tools(data: RecipeInput, names: Names) -> list[ResolvedTool]:
    if len(data.tools) > MAX_TOOL_LINES:
        raise LimitReachedError(
            _("A recipe can have up to %(max)d tools.") % {"max": MAX_TOOL_LINES}
        )
    found: list[ResolvedTool] = []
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
        found.append(ResolvedTool(tool, "" if tool is not None else text, entry.required))
    return found


def validated_header(data: RecipeInput) -> str:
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


def validated_output(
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


def ensure_name_free(household: Household, name: str, *, exclude: Recipe | None = None) -> None:
    taken = Recipe.objects.filter(household=household, name_en__iexact=name)
    if exclude is not None:
        taken = taken.exclude(pk=exclude.pk)
    if taken.exists():
        raise InvalidRecipeError(_("You already have a recipe with this name."))


def ensure_room(household: Household) -> None:
    if Recipe.objects.filter(household=household).count() >= MAX_RECIPES:
        raise LimitReachedError(_("You have as many recipes as are allowed."))
