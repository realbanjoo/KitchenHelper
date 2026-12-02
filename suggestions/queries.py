"""Use soon: stock that expires within days, whether the plan uses it, and what to cook or eat.

Read-only. Nothing is added or changed: the pages link to the existing add forms, pre-filled.
A fixed number of queries, however big the stock, the plan or the recipe list is.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone, translation
from django.utils.translation import gettext, ngettext

from catalog.measures import Level, MeasureType
from catalog.models import Ingredient
from core.i18n import normalize
from households.models import Household
from inventory.defaults import EXPIRING_SOON_DAYS, format_portions, format_quantity, level_label
from inventory.models import CustomIngredient, StockItem, StockKind
from plans import coverage
from plans.coverage import stock_key, stock_of
from plans.models import Kind, PlanEntry, Status
from recipes import queries as recipe_queries
from recipes.models import Recipe

MAX_IDEAS = 5
ZERO = Decimal(0)


@dataclass(frozen=True)
class Expiring:
    """An ingredient the plan does not (fully) use and that expires within days."""

    key: str
    label: str
    amount_text: str
    when: str
    status: str  # "unused" or "partly"
    note: str


@dataclass(frozen=True)
class Idea:
    """A recipe that would use some of it. ``missing`` counts what stock lacks for it."""

    recipe: Recipe
    label: str
    uses: tuple[str, ...]
    missing: int


@dataclass(frozen=True)
class DishSoon:
    """A prepared dish that expires within days and is not planned to be eaten."""

    item: StockItem
    name: str
    portions_text: str
    when: str


@dataclass(frozen=True)
class UseSoon:
    items: tuple[Expiring, ...]
    ideas: tuple[Idea, ...]
    dishes: tuple[DishSoon, ...]
    only_label: str = ""  # set when the card is limited to one ingredient
    keys: frozenset[str] = frozenset()  # every flagged ingredient, whatever the card is limited to
    dish_ids: frozenset[int] = frozenset()


@dataclass
class _Held:
    key: str
    label: str
    item: Ingredient | CustomIngredient
    amount: Decimal | None
    days_left: int
    level: Level | None = None  # the lowest level among the lines, for level ingredients


def _lower(a: Level | None, b: Level | None) -> Level | None:
    if a is None or b is None:
        return a or b
    order = list(Level)
    return a if order.index(a) >= order.index(b) else b


def when(expiry: date, today: date) -> str:
    """ "today", "tomorrow" or "in 3 days"."""
    left = (expiry - today).days
    if left <= 0:
        return gettext("today")
    if left == 1:
        return gettext("tomorrow")
    return ngettext("in %(n)d day", "in %(n)d days", left) % {"n": left}


def _expiring(household: Household, today: date) -> dict[str, _Held]:
    """Ingredient lines expiring today or within the window, added up per ingredient."""
    lines = StockItem.objects.filter(
        household=household,
        kind=StockKind.INGREDIENT,
        expiry_date__gte=today,
        expiry_date__lte=today + timedelta(days=EXPIRING_SOON_DAYS),
    ).select_related("ingredient", "custom_ingredient")
    held: dict[str, _Held] = {}
    for line in lines:
        item = line.ingredient or line.custom_ingredient
        if item is None or (isinstance(item, Ingredient) and item.always_available):
            continue
        if line.level == Level.OUT or (line.amount is None and not line.level):
            continue
        key = stock_key(line.ingredient_id, line.custom_ingredient_id)
        days_left = (line.expiry_date - today).days if line.expiry_date else 0
        if key not in held:
            level = Level(line.level) if line.level else None
            held[key] = _Held(key, line.display_name, item, line.amount, days_left, level)
            continue
        found = held[key]
        if line.amount is not None:
            found.amount = (found.amount or ZERO) + line.amount
        if line.level:
            found.level = _lower(found.level, Level(line.level))
        found.days_left = min(found.days_left, days_left)
    return held


def _classify(
    held: dict[str, _Held], needs: dict[str, Decimal | None], today: date
) -> list[Expiring]:
    """Keep what the plan does not use up, with a note saying what happens to it.

    The plan is taken to use the soonest-expiring lines first, as cooking does (``consume``), so
    its need is compared with the expiring amount only. A need smaller than that leaves a rest.
    """
    flagged: list[Expiring] = []
    for found in sorted(held.values(), key=lambda f: (f.days_left, normalize(f.label))):
        measure = MeasureType(found.item.measure_type)
        text = format_quantity(measure, found.amount, None) if found.amount is not None else ""
        if found.amount is None and found.level is not None:
            text = level_label(found.level)
        when_text = when(today + timedelta(days=found.days_left), today)
        if found.key not in needs:
            note = gettext("nothing in your plan uses it")
            status = "unused"
        else:
            planned = needs[found.key]
            if planned is None or found.amount is None or planned >= found.amount:
                continue
            left = format_quantity(measure, found.amount - planned, None)
            note = gettext("about %(left)s would be left over") % {"left": left}
            status = "partly"
        flagged.append(Expiring(found.key, found.label, text, when_text, status, note))
    return flagged


def _ideas(
    household: Household, wanted: dict[str, _Held], planned_recipes: set[int]
) -> tuple[Idea, ...]:
    """Recipes using the most of what is expiring, then missing the least from stock."""
    ingredient_ids = [f.item.pk for f in wanted.values() if isinstance(f.item, Ingredient)]
    custom_ids = [f.item.pk for f in wanted.values() if isinstance(f.item, CustomIngredient)]
    if not (ingredient_ids or custom_ids):
        return ()
    uses_it = Q(ingredients__ingredient__in=ingredient_ids) | Q(
        ingredients__custom_ingredient__in=custom_ids
    )
    candidates = list(
        Recipe.objects.filter(recipe_queries.visible(household))
        .filter(uses_it)
        .exclude(pk__in=planned_recipes)
        .distinct()
    )
    if not candidates:
        return ()
    lines = coverage.lines_of(candidates)
    stock = stock_of(household)
    language = translation.get_language()
    ideas: list[Idea] = []
    for recipe in candidates:
        found = lines.get(recipe.pk, [])
        keys = {stock_key(line.ingredient_id, line.custom_ingredient_id) for line in found}
        uses = tuple(sorted((w.label for k, w in wanted.items() if k in keys), key=normalize))
        needs = coverage.needs_of(recipe, recipe.servings, found)
        short = coverage.balance([(recipe.pk, needs)], stock)[recipe.pk]
        ideas.append(Idea(recipe, recipe.name_for(language), uses, len(short)))
    ideas.sort(key=lambda idea: (-len(idea.uses), idea.missing, normalize(idea.label)))
    return tuple(ideas[:MAX_IDEAS])


def _dishes(household: Household, today: date) -> tuple[DishSoon, ...]:
    planned = PlanEntry.objects.filter(
        household=household, kind=Kind.STOCK, status=Status.PLANNED, stock_item__isnull=False
    ).values_list("stock_item_id", flat=True)
    lines = (
        StockItem.objects.filter(
            household=household,
            kind=StockKind.DISH,
            expiry_date__gte=today,
            expiry_date__lte=today + timedelta(days=EXPIRING_SOON_DAYS),
        )
        .exclude(pk__in=planned)
        .order_by("expiry_date", "name")
    )
    return tuple(
        DishSoon(
            line,
            line.name,
            format_portions(line.amount or ZERO),
            when(line.expiry_date or today, today),
        )
        for line in lines
    )


def use_soon(
    household: Household, *, only: str | None = None, today: date | None = None
) -> UseSoon | None:
    """What expires soon and what to do with it, or None when there is nothing to say.

    ``only`` limits the card to one ingredient (a key such as ``i:12``); an unknown key is ignored.
    """
    day = today if today is not None else timezone.localdate()
    held = _expiring(household, day)
    entries = list(
        PlanEntry.objects.filter(household=household, status=Status.PLANNED).select_related(
            "recipe"
        )
    )
    flagged = _classify(held, coverage.plan_needs(entries), day)
    all_keys = frozenset(item.key for item in flagged)
    only_label = ""
    if only in {item.key for item in flagged}:
        flagged = [item for item in flagged if item.key == only]
        only_label = flagged[0].label
    wanted = {item.key: held[item.key] for item in flagged}
    planned_recipes = {entry.recipe_id for entry in entries if entry.recipe_id is not None}
    ideas = _ideas(household, wanted, planned_recipes)
    all_dishes = _dishes(household, day)
    dishes = () if only_label else all_dishes
    if not (flagged or dishes):
        return None
    dish_ids = frozenset(dish.item.pk for dish in all_dishes)
    return UseSoon(tuple(flagged), ideas, dishes, only_label, all_keys, dish_ids)
