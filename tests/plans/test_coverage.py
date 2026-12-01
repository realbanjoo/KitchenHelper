"""Tests for what the plan lacks: a running balance over stock, and missing tools."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from catalog.measures import Level, MeasureType
from inventory import services as inventory_services
from plans import coverage
from plans.coverage import Need, Stock
from plans.models import Kind, PlanEntry, Status
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, ToolInput

D = Decimal


# --- The pure core ---------------------------------------------------------------------------


def need(key: str, amount: str | None, label: str = "Flour") -> Need:
    return Need(key, label, D(amount) if amount is not None else None, MeasureType.WEIGHT, "g")


@pytest.mark.unit
def test_two_items_cannot_both_count_the_same_stock() -> None:
    stock = Stock(amounts={"i:1": D(400)}, levels_available=frozenset())
    result = coverage.balance([(1, [need("i:1", "300")]), (2, [need("i:1", "300")])], stock)
    assert result[1] == () and [(s.label, s.missing) for s in result[2]] == [("Flour", D(200))]


@pytest.mark.unit
def test_an_exact_fit_is_covered() -> None:
    stock = Stock(amounts={"i:1": D(300)}, levels_available=frozenset())
    assert coverage.balance([(1, [need("i:1", "300")])], stock) == {1: ()}


@pytest.mark.unit
def test_the_order_of_the_list_decides_who_gets_the_stock() -> None:
    stock = Stock(amounts={"i:1": D(300)}, levels_available=frozenset())
    first = coverage.balance([(1, [need("i:1", "300")]), (2, [need("i:1", "100")])], stock)
    second = coverage.balance([(2, [need("i:1", "100")]), (1, [need("i:1", "300")])], stock)
    assert first[1] == () and first[2][0].missing == D(100)
    assert second[2] == () and second[1][0].missing == D(100)


@pytest.mark.unit
def test_nothing_in_stock_means_the_whole_amount_is_missing() -> None:
    result = coverage.balance([(1, [need("i:1", "250")])], Stock({}, frozenset()))
    assert result[1][0].missing == D(250) and result[1][0].text == "250 g"


@pytest.mark.unit
def test_a_level_ingredient_is_short_only_when_it_is_out_or_absent() -> None:
    salt = Need("i:9", "Salt", None, MeasureType.LEVEL, "level")
    assert coverage.balance([(1, [salt])], Stock({}, frozenset({"i:9"}))) == {1: ()}
    short = coverage.balance([(1, [salt])], Stock({}, frozenset()))[1]
    assert short[0].missing is None and short[0].label == "Salt"


@pytest.mark.unit
def test_an_empty_plan_has_nothing_missing() -> None:
    assert coverage.balance([], Stock({}, frozenset())) == {}


# --- With the database -----------------------------------------------------------------------


def make_recipe(
    actor: Any, household: Any, name: str, lines: tuple[IngredientInput, ...], **kw: Any
) -> Any:
    data = RecipeInput(
        name, kw.get("servings", 4), None, None, None, lines, (), kw.get("tools", ())
    )
    return recipe_services.create_recipe(actor=actor, household=household, data=data)


def plan(household: Any, recipe: Any, servings: int = 4, **fields: Any) -> PlanEntry:
    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.COOK,
        "recipe": recipe,
        "title": recipe.name_en if recipe else "Meal",
        "servings": servings,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)


def stock(actor: Any, household: Any, ingredient: Any, amount: str) -> None:
    inventory_services.add_stock(
        actor=actor,
        household=household,
        ingredient=ingredient,
        amount=D(amount),
        level=None,
        location="pantry",
        expiry_date=date(2027, 1, 1),
    )


def run(household: Any) -> dict[int, coverage.Coverage]:
    entries = list(PlanEntry.objects.filter(household=household).select_related("recipe"))
    return coverage.coverage(household, entries)


@pytest.mark.integration
@pytest.mark.django_db
def test_stock_lines_are_added_up_and_the_recipe_is_scaled_to_the_portions(
    ana: Any, household: Any, flour: Any
) -> None:
    recipe = make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),))
    stock(ana, household, flour, "400")
    stock(ana, household, flour, "400")  # a second line: 800 g in all
    covered = plan(household, recipe, servings=4)  # needs 300 g
    short = plan(household, recipe, servings=8)  # needs 600 g, only 500 g left
    result = run(household)
    assert result[covered.pk].short == ()
    assert [(s.label, s.missing) for s in result[short.pk].short] == [("Wheat flour", D(100))]


@pytest.mark.integration
@pytest.mark.django_db
def test_other_kinds_and_done_items_are_not_part_of_the_balance(
    ana: Any, household: Any, flour: Any
) -> None:
    recipe = make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),))
    from django.utils import timezone

    done = plan(household, recipe, status=Status.DONE, done_at=timezone.now())
    bought = plan(household, None, kind=Kind.BOUGHT, title="Lasagne")
    cooking = plan(household, recipe)
    result = run(household)
    assert set(result) == {cooking.pk} and done.pk not in result and bought.pk not in result
    assert result[cooking.pk].short[0].missing == D(300)  # the done item did not take stock


@pytest.mark.integration
@pytest.mark.django_db
def test_always_available_ingredients_are_never_short(ana: Any, household: Any, water: Any) -> None:
    recipe = make_recipe(ana, household, "Soup", (IngredientInput("Water", D(1000)),))
    plan(household, recipe)
    (only,) = run(household).values()
    assert only.short == ()


@pytest.mark.integration
@pytest.mark.django_db
def test_custom_ingredients_are_counted_apart_from_catalog_ones(ana: Any, household: Any) -> None:
    sauce = inventory_services.create_custom_ingredient(
        actor=ana, household=household, name="Tomato sauce", measure_type=MeasureType.WEIGHT
    )
    recipe = make_recipe(ana, household, "Pasta", (IngredientInput("Tomato sauce", D(200)),))
    inventory_services.add_stock(
        actor=ana,
        household=household,
        ingredient=sauce,
        amount=D(150),
        level=None,
        location="fridge",
        expiry_date=None,
    )
    plan(household, recipe)
    (only,) = run(household).values()
    assert [(s.label, s.missing) for s in only.short] == [("Tomato sauce", D(50))]
    assert only.short[0].custom_ingredient == sauce and only.short[0].ingredient is None


@pytest.mark.integration
@pytest.mark.django_db
def test_level_ingredients_follow_their_level(ana: Any, household: Any, salt: Any) -> None:
    recipe = make_recipe(ana, household, "Salty", (IngredientInput("Salt", None),))
    plan(household, recipe)
    (absent,) = run(household).values()
    assert absent.short[0].missing is None
    inventory_services.add_stock(
        actor=ana,
        household=household,
        ingredient=salt,
        amount=None,
        level=Level.A_BIT,
        location="pantry",
        expiry_date=None,
    )
    (present,) = run(household).values()
    assert present.short == ()


@pytest.mark.integration
@pytest.mark.django_db
def test_another_households_stock_does_not_count(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    recipe = make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),))
    stock(marc, other_household, flour, "900")
    plan(household, recipe)
    (only,) = run(household).values()
    assert only.short[0].missing == D(300)


@pytest.mark.integration
@pytest.mark.django_db
def test_missing_required_tools_are_named_and_optional_ones_are_not(
    ana: Any, household: Any, flour: Any, pan: Any, pot: Any
) -> None:
    recipe = make_recipe(
        ana,
        household,
        "Bread",
        (IngredientInput("Wheat flour", D(300)),),
        tools=(ToolInput("Pan", True), ToolInput("Pot", False)),
    )
    plan(household, recipe)
    (only,) = run(household).values()
    assert only.missing_tools == ("Pan",)


@pytest.mark.integration
@pytest.mark.django_db
def test_an_item_whose_recipe_was_deleted_has_nothing_missing(
    ana: Any, household: Any, flour: Any
) -> None:
    recipe = make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),))
    item = plan(household, recipe)
    recipe.delete()
    assert run(household)[item.pk] == coverage.Coverage((), ())


@pytest.mark.integration
@pytest.mark.django_db
def test_the_number_of_queries_does_not_grow_with_the_plan(
    ana: Any, household: Any, flour: Any, django_assert_max_num_queries: Any
) -> None:
    recipe = make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),))
    for _ in range(8):
        plan(household, recipe)
    entries = list(PlanEntry.objects.filter(household=household).select_related("recipe"))
    with django_assert_max_num_queries(5):
        coverage.coverage(household, entries)
