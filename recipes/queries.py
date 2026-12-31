"""What the recipe pages read: the list, the filters and the scaled detail."""

from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Q
from django.utils import translation

from catalog.icons import icon_for_food
from catalog.measures import MeasureType
from core.i18n import normalize, pick_name
from households.models import Household
from inventory.defaults import format_number, format_quantity
from inventory.models import OwnedTool
from recipes.errors import RecipeNotFoundError
from recipes.models import Recipe, RecipeTool
from recipes.scaling import clamp_servings, scale_amount, tidy_amount

SCOPES = ("all", "mine", "catalog")


@dataclass(frozen=True)
class RecipeRow:
    """One recipe in the list."""

    recipe: Recipe
    label: str
    mine: bool
    icon: str = ""

    @property
    def minutes(self) -> int:
        """Preparation and cooking together; 0 when neither is known."""
        return (self.recipe.prep_minutes or 0) + (self.recipe.cook_minutes or 0)


@dataclass(frozen=True)
class LineView:
    """One food line, scaled and worded for reading."""

    label: str
    amount_text: str
    measure_text: str
    note: str
    icon: str = ""


@dataclass(frozen=True)
class ToolView:
    label: str
    required: bool
    owned: bool
    key: str | None


@dataclass(frozen=True)
class RecipeDetail:
    recipe: Recipe
    label: str
    servings: int
    base_servings: int
    mine: bool
    lines: tuple[LineView, ...]
    steps: tuple[str, ...]
    tools: tuple[ToolView, ...]
    missing_required: tuple[str, ...]
    makes: str = ""


def visible(household: Household) -> Q:
    """Recipes a household can use: the catalog's and its own."""
    return Q(household__isnull=True) | Q(household=household)


def recipes_for_household(
    household: Household, *, scope: str = "all", query: str = "", language: str | None = None
) -> list[RecipeRow]:
    """Catalog recipes plus this household's own, filtered, by name in the active language.

    One database query; the search ignores case, accents and language (the lists are small).
    """
    lang = language if language is not None else translation.get_language()
    recipes = Recipe.objects.filter(visible(household)).select_related("output_food")
    if scope == "mine":
        recipes = recipes.filter(household=household)
    elif scope == "catalog":
        recipes = recipes.filter(household__isnull=True)
    wanted = normalize(query)
    rows: list[RecipeRow] = []
    for recipe in recipes:
        if (
            wanted
            and wanted not in normalize(recipe.name_en)
            and wanted not in normalize(recipe.name_fr)
        ):
            continue
        icon = icon_for_food(recipe.output_food)
        rows.append(RecipeRow(recipe, recipe.name_for(lang), not recipe.is_catalog, icon))
    rows.sort(key=lambda row: normalize(row.label))
    return rows


def visible_recipe(household: Household, recipe_id: int) -> Recipe:
    """A catalog recipe or one of the household's own, else ``RecipeNotFoundError``."""
    try:
        return Recipe.objects.select_related("output_food").get(visible(household), pk=recipe_id)
    except Recipe.DoesNotExist:
        raise RecipeNotFoundError("That recipe does not exist.") from None


def _scaled_measure(quantity: Decimal | None, base: int, wanted: int, name: str) -> str:
    if quantity is None or not name:
        return ""
    value = tidy_amount(MeasureType.COUNT, scale_amount(quantity, base, wanted))
    return f"{format_number(value)} {name}"


def tool_status(
    household: Household, recipes: list[Recipe], *, language: str | None = None
) -> dict[int, tuple[ToolView, ...]]:
    """Each recipe's tools, and whether the household owns them. Two queries in all."""
    lang = language if language is not None else translation.get_language()
    owned_tools = set(
        OwnedTool.objects.filter(household=household).values_list("tool_id", flat=True)
    )
    status: dict[int, list[ToolView]] = {recipe.pk: [] for recipe in recipes}
    wanted = RecipeTool.objects.filter(recipe__in=recipes).select_related("tool").order_by("id")
    for entry in wanted:
        view = ToolView(
            entry.tool.name_for(lang), entry.required, entry.tool_id in owned_tools, entry.tool.key
        )
        status[entry.recipe_id].append(view)
    return {recipe_id: tuple(views) for recipe_id, views in status.items()}


def _makes_text(recipe: Recipe, base: int, wanted: int, language: str) -> str:
    """What the recipe makes for ``wanted`` servings: the amount and the food's name."""
    food = recipe.output_food
    measure = MeasureType(food.measure_type)
    amount = tidy_amount(measure, scale_amount(recipe.output_amount, base, wanted))
    quantity = format_quantity(measure, amount, None)
    name = food.name_for(language)
    if name == recipe.name_for(language):
        return quantity
    return f"{quantity} · {name}"


def recipe_detail(
    household: Household, recipe_id: int, servings: str | None, *, language: str | None = None
) -> RecipeDetail:
    """One recipe with amounts scaled to ``servings`` (display only), steps and tool status."""
    lang = language if language is not None else (translation.get_language() or "en")
    recipe = visible_recipe(household, recipe_id)
    base = recipe.servings
    wanted = clamp_servings(servings, default=base)

    lines: list[LineView] = []
    for line in recipe.ingredients.select_related("food"):
        item = line.food
        label = item.name_for(lang)
        amount_text = ""
        if line.quantity is not None:
            measure = MeasureType(item.measure_type)
            amount = tidy_amount(measure, scale_amount(line.quantity, base, wanted))
            amount_text = format_quantity(measure, amount, None)
        measure_text = _scaled_measure(
            line.measure_quantity, base, wanted, pick_name(line.measure_en, line.measure_fr, lang)
        )
        lines.append(
            LineView(
                label,
                amount_text,
                measure_text,
                pick_name(line.note_en, line.note_fr, lang),
                icon_for_food(item),
            )
        )

    steps = tuple(pick_name(step.text_en, step.text_fr, lang) for step in recipe.steps.all())

    tools = tool_status(household, [recipe], language=lang)[recipe.pk]
    missing = tuple(tool.label for tool in tools if tool.required and not tool.owned)
    return RecipeDetail(
        recipe=recipe,
        label=recipe.name_for(lang),
        servings=wanted,
        base_servings=base,
        mine=not recipe.is_catalog,
        lines=tuple(lines),
        steps=steps,
        tools=tools,
        missing_required=missing,
        makes=_makes_text(recipe, base, wanted, lang),
    )
