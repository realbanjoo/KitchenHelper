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
from tests.helpers import bare_stock_entry

D = Decimal


# --- The pure core ---------------------------------------------------------------------------


def need(key: str, amount: str | None, label: str = "Flour") -> Need:
    return Need(key, label, D(amount) if amount is not None else None, MeasureType.WEIGHT, "g")


@pytest.mark.unit
def test_two_items_cannot_both_count_the_same_stock() -> None:
    stock = Stock(amounts={"f:1": D(400)}, levels_available=frozenset())
    result = coverage.balance([(1, [need("f:1", "300")]), (2, [need("f:1", "300")])], stock)
    assert result[1] == () and [(s.label, s.missing) for s in result[2]] == [("Flour", D(200))]


@pytest.mark.unit
def test_an_exact_fit_is_covered() -> None:
    stock = Stock(amounts={"f:1": D(300)}, levels_available=frozenset())
    assert coverage.balance([(1, [need("f:1", "300")])], stock) == {1: ()}


@pytest.mark.unit
def test_the_order_of_the_list_decides_who_gets_the_stock() -> None:
    stock = Stock(amounts={"f:1": D(300)}, levels_available=frozenset())
    first = coverage.balance([(1, [need("f:1", "300")]), (2, [need("f:1", "100")])], stock)
    second = coverage.balance([(2, [need("f:1", "100")]), (1, [need("f:1", "300")])], stock)
    assert first[1] == () and first[2][0].missing == D(100)
    assert second[2] == () and second[1][0].missing == D(100)


@pytest.mark.unit
def test_nothing_in_stock_means_the_whole_amount_is_missing() -> None:
    result = coverage.balance([(1, [need("f:1", "250")])], Stock({}, frozenset()))
    assert result[1][0].missing == D(250) and result[1][0].text == "250 g"


@pytest.mark.unit
def test_a_level_ingredient_is_short_only_when_it_is_out_or_absent() -> None:
    salt = Need("f:9", "Salt", None, MeasureType.LEVEL, "level")
    assert coverage.balance([(1, [salt])], Stock({}, frozenset({"f:9"}))) == {1: ()}
    short = coverage.balance([(1, [salt])], Stock({}, frozenset()))[1]
    assert short[0].missing is None and short[0].label == "Salt"


@pytest.mark.unit
def test_an_empty_plan_has_nothing_missing() -> None:
    assert coverage.balance([], Stock({}, frozenset())) == {}


def make_output(key: str, amount: str, producer: int = 1, title: str = "Rice batch") -> Any:
    return coverage.Output(producer, key, D(amount), title)


@pytest.mark.unit
def test_food_a_planned_meal_prep_makes_covers_another_items_need() -> None:
    items = [(2, [need("f:5", "200", "Cooked rice")]), (1, [])]  # the consumer comes first
    result = coverage.walk(items, Stock({}, frozenset()), [make_output("f:5", "600")])
    shortages, planned = result[2]
    assert shortages == () and [(p.label, p.text, p.producer) for p in planned] == [
        ("Cooked rice", "200 g", "Rice batch")
    ]


@pytest.mark.unit
def test_planned_output_covers_what_stock_does_not_and_stock_is_used_first() -> None:
    stock = Stock({"f:5": D(100)}, frozenset())
    result = coverage.walk(
        [(2, [need("f:5", "250", "Cooked rice")])], stock, [make_output("f:5", "100")]
    )
    shortages, planned = result[2]
    assert [(s.missing) for s in shortages] == [D(50)]  # 100 stock + 100 planned of 250
    assert [p.text for p in planned] == ["100 g"]


@pytest.mark.unit
def test_an_item_never_uses_its_own_output() -> None:
    items = [(1, [need("f:5", "100", "Cooked rice")])]
    result = coverage.balance(items, Stock({}, frozenset()), [make_output("f:5", "600", 1)])
    assert [s.missing for s in result[1]] == [D(100)]


@pytest.mark.unit
def test_two_consumers_share_one_output_in_plan_order() -> None:
    items = [(2, [need("f:5", "400")]), (3, [need("f:5", "400")]), (1, [])]
    result = coverage.balance(items, Stock({}, frozenset()), [make_output("f:5", "600")])
    assert result[2] == () and [s.missing for s in result[3]] == [D(200)]


@pytest.mark.unit
def test_output_of_another_food_is_not_used() -> None:
    result = coverage.balance(
        [(2, [need("f:5", "100")])], Stock({}, frozenset()), [make_output("f:6", "600")]
    )
    assert [s.missing for s in result[2]] == [D(100)]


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
        food=ingredient,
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
    bought = bare_stock_entry(household, "Lasagne")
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
def test_a_household_food_is_counted_like_a_catalog_food(ana: Any, household: Any) -> None:
    sauce = inventory_services.create_food(
        actor=ana, household=household, name="Tomato sauce", measure_type=MeasureType.WEIGHT
    )
    recipe = make_recipe(ana, household, "Pasta", (IngredientInput("Tomato sauce", D(200)),))
    inventory_services.add_stock(
        actor=ana,
        household=household,
        food=sauce,
        amount=D(150),
        level=None,
        location="fridge",
        expiry_date=None,
    )
    plan(household, recipe)
    (only,) = run(household).values()
    assert [(s.label, s.missing) for s in only.short] == [("Tomato sauce", D(50))]
    assert only.short[0].food == sauce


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
        food=salt,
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


@pytest.fixture
def rice(db: None) -> Any:
    from catalog.models import Food

    return Food.objects.create(
        key="cooked_rice", name_en="Cooked rice", name_fr="Riz cuit", measure_type="weight",
        unit="g", default_location="fridge", default_shelf_life_days=3,
    )  # fmt: skip


@pytest.fixture
def rice_recipes(ana: Any, household: Any, flour: Any, rice: Any) -> tuple[Any, Any]:
    """A batch that makes 600 g of cooked rice for 4 portions, and a bowl that needs 150 g."""
    batch = recipe_services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "Rice batch", 4, None, None, None, (IngredientInput("Wheat flour", D(100)),), (), (),
            output_food="Cooked rice", output_amount=D(600),
        ),
    )  # fmt: skip
    bowl = make_recipe(ana, household, "Rice bowl", (IngredientInput("Cooked rice", D(150)),))
    return batch, bowl


@pytest.mark.integration
@pytest.mark.django_db
def test_a_planned_meal_prep_covers_a_recipe_that_needs_its_food_in_either_plan_order(
    ana: Any, household: Any, rice_recipes: tuple[Any, Any]
) -> None:
    batch, bowl = rice_recipes
    first = plan(household, bowl, servings=4)  # planned before the batch is
    prep = plan(household, batch, kind=Kind.PREP, servings=4)
    result = run(household)
    assert result[first.pk].short == ()
    (source,) = result[first.pk].from_plan
    assert (source.label, source.text, source.producer) == ("Cooked rice", "150 g", "Rice batch")
    assert result[prep.pk].from_plan == ()


@pytest.mark.integration
@pytest.mark.django_db
def test_a_plain_cook_a_done_item_and_a_changed_portion_count_follow_the_rules(
    ana: Any, household: Any, rice_recipes: tuple[Any, Any]
) -> None:
    from django.utils import timezone

    batch, bowl = rice_recipes
    plan(household, batch, kind=Kind.COOK, servings=4)  # a plain cook keeps nothing
    plan(household, batch, kind=Kind.PREP, status=Status.DONE, done_at=timezone.now())
    consumer = plan(household, bowl)
    assert [s.missing for s in run(household)[consumer.pk].short] == [D(150)]
    plan(household, batch, kind=Kind.PREP, servings=1)  # 150 g exactly
    assert run(household)[consumer.pk].short == ()


@pytest.mark.integration
@pytest.mark.django_db
def test_the_grocery_list_shrinks_with_planned_output(
    ana: Any, household: Any, rice_recipes: tuple[Any, Any]
) -> None:
    from groceries import queries

    batch, bowl = rice_recipes
    plan(household, bowl)
    assert [line.label for line in queries.grocery_list(household).ingredients] == ["Cooked rice"]
    plan(household, batch, kind=Kind.PREP)
    labels = {line.label for line in queries.grocery_list(household).ingredients}
    assert labels == {"Wheat flour"}  # the batch needs flour; the rice is covered


@pytest.mark.integration
@pytest.mark.django_db
def test_the_coverage_query_count_does_not_grow_with_planned_output(
    ana: Any, household: Any, rice_recipes: tuple[Any, Any], django_assert_max_num_queries: Any
) -> None:
    batch, bowl = rice_recipes
    for _ in range(4):
        plan(household, batch, kind=Kind.PREP)
        plan(household, bowl)
    entries = list(
        PlanEntry.objects.filter(household=household).select_related("recipe__output_food")
    )
    with django_assert_max_num_queries(5):
        coverage.coverage(household, entries)
