"""Grouping the grocery list by aisle or by recipe: presentation only, never the content."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone, translation

from catalog.models import Ingredient
from groceries import queries
from plans.models import Kind
from recipes.services import IngredientInput, ToolInput
from tests.groceries.helpers import plan, recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


@pytest.fixture
def shop(flour: Any, milk: Any, onion: Any) -> dict[str, Any]:
    Ingredient.objects.filter(pk=flour.pk).update(aisle="pantry")
    Ingredient.objects.filter(pk=milk.pk).update(aisle="dairy_eggs")
    Ingredient.objects.filter(pk=onion.pk).update(aisle="produce")
    return {"flour": flour, "milk": milk, "onion": onion}


def test_lines_group_by_aisle_in_walk_order_and_sort_by_name(
    ana: Any, household: Any, shop: dict[str, Any]
) -> None:
    Ingredient.objects.create(
        key="eggplant", name_en="Eggplant", name_fr="Aubergine", measure_type="count",
        unit="item", default_location="fridge", aisle="produce",
    )  # fmt: skip
    Ingredient.objects.create(
        key="endive", name_en="Endive", name_fr="Épinard", measure_type="count",
        unit="item", default_location="fridge", aisle="produce",
    )  # fmt: skip
    lines = (
        IngredientInput("Wheat flour", D(300)),
        IngredientInput("Milk", D(500)),
        IngredientInput("Onion", D(2)),
        IngredientInput("Eggplant", D(1)),
        IngredientInput("Endive", D(1)),
    )
    plan(household, recipe(ana, household, "Stew", lines))
    with translation.override("fr"):
        groups = queries.by_aisle(queries.grocery_list(household))
    assert [group.aisle for group in groups] == ["produce", "dairy_eggs", "pantry"]
    # "Épinard" sorts with the E, not after Z
    assert [line.label for line in groups[0].lines] == ["Aubergine", "Épinard", "Oignon"]
    assert [group.label for group in groups] == [
        "Fruits et légumes",
        "Produits laitiers et œufs",
        "Épicerie",
    ]


def test_a_shared_ingredient_is_one_line_in_the_aisle_view(
    ana: Any, household: Any, shop: dict[str, Any]
) -> None:
    plan(household, recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),)))
    plan(household, recipe(ana, household, "Cake", (IngredientInput("Wheat flour", D(200)),)))
    (group,) = queries.by_aisle(queries.grocery_list(household))
    (line,) = group.lines
    assert line.missing == D(500) and line.needed_for == ("Bread", "Cake")


def test_the_recipe_view_puts_a_shared_ingredient_once_under_the_first_recipe(
    ana: Any, household: Any, shop: dict[str, Any], pan: Any
) -> None:
    plan(household, recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),)))
    plan(
        household,
        recipe(
            ana, household, "Cake",
            (IngredientInput("Wheat flour", D(200)), IngredientInput("Milk", D(100))),
            (ToolInput("Pan", True),),
        ),
    )  # fmt: skip
    groups = queries.by_recipe(queries.grocery_list(household))
    assert [group.title for group in groups] == ["Bread", "Cake"]
    assert [line.label for line in groups[0].lines] == ["Wheat flour"]
    assert [line.label for line in groups[1].lines] == ["Milk"]
    assert groups[0].lines[0].needed_for == ("Bread", "Cake")  # the "also for" hint
    assert [tool.label for tool in groups[1].tools] == ["Pan"]


def test_a_recipe_with_nothing_to_buy_has_no_section(
    ana: Any, household: Any, shop: dict[str, Any]
) -> None:
    plan(household, recipe(ana, household, "Water", ()))
    plan(household, recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),)))
    assert [group.title for group in queries.by_recipe(queries.grocery_list(household))] == [
        "Bread"
    ]


def test_ready_meals_and_running_out_stay_out_of_both_groupings(
    ana: Any, household: Any, shop: dict[str, Any], salt: Any
) -> None:
    from catalog.measures import Level
    from inventory import services as inventory_services

    inventory_services.add_stock(
        actor=ana, household=household, ingredient=salt, amount=None, level=Level.OUT,
        location="pantry", expiry_date=None,
    )  # fmt: skip
    plan(household, None, kind=Kind.BOUGHT, title="Pizza", servings=2)
    grocery = queries.grocery_list(household)
    assert [line.label for line in grocery.running_out] == ["Salt"]
    assert queries.by_aisle(grocery) == () and queries.by_recipe(grocery) == ()
    assert [meal.title for meal in grocery.meals] == ["Pizza"]


def test_grouping_never_changes_the_signature(
    ana: Any, household: Any, shop: dict[str, Any]
) -> None:
    plan(household, recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),)))
    grocery = queries.grocery_list(household)
    before = grocery.signature
    queries.by_aisle(grocery)
    queries.by_recipe(grocery)
    assert grocery.signature == before


def test_an_unexpected_aisle_value_is_shown_with_other_not_dropped(
    ana: Any, household: Any, shop: dict[str, Any]
) -> None:
    Ingredient.objects.filter(pk=shop["flour"].pk).update(aisle="attic")
    plan(household, recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),)))
    (group,) = queries.by_aisle(queries.grocery_list(household))
    assert group.aisle == "other" and [line.label for line in group.lines] == ["Wheat flour"]
