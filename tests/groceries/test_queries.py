"""Tests for the grocery list: what the plan needs that stock does not cover."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone

from catalog.measures import Level
from groceries import queries
from inventory import services as inventory_services
from inventory import tools as inventory_tools
from plans.models import Status
from recipes.services import IngredientInput, ToolInput
from tests.groceries.helpers import plan, recipe, stock
from tests.helpers import buy_entry

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


def flour_recipe(ana: Any, household: Any, name: str = "Bread", amount: int = 300) -> Any:
    return recipe(ana, household, name, (IngredientInput("Wheat flour", D(amount)),))


def test_an_empty_plan_needs_nothing(ana: Any, household: Any) -> None:
    result = queries.grocery_list(household)
    assert result.is_empty and result.signature == "|"


def test_a_shortage_becomes_a_line_with_the_amount_and_who_needs_it(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, flour_recipe(ana, household))
    (line,) = queries.grocery_list(household).ingredients
    assert (line.label, line.missing, line.text, line.needed_for) == (
        "Wheat flour",
        D(300),
        "300 g",
        ("Bread",),
    )


def test_what_stock_covers_is_not_listed(ana: Any, household: Any, flour: Any) -> None:
    stock(ana, household, flour, "500")
    plan(household, flour_recipe(ana, household))
    assert queries.grocery_list(household).ingredients == ()


def test_the_same_ingredient_for_several_items_is_one_merged_line(
    ana: Any, household: Any, flour: Any
) -> None:
    stock(ana, household, flour, "100")
    plan(household, flour_recipe(ana, household, "Bread"))
    plan(household, flour_recipe(ana, household, "Pie", 500))
    (line,) = queries.grocery_list(household).ingredients
    assert line.missing == D(700)  # 800 needed, 100 in stock
    assert line.needed_for == ("Bread", "Pie")


def test_only_the_items_that_are_still_short_are_named(
    ana: Any, household: Any, flour: Any
) -> None:
    stock(ana, household, flour, "400")
    plan(household, flour_recipe(ana, household, "Bread"))  # takes 300 of the 400
    plan(household, flour_recipe(ana, household, "Pie", 500))  # has 100 left: short 400
    (line,) = queries.grocery_list(household).ingredients
    assert (line.missing, line.needed_for) == (D(400), ("Pie",))


def test_a_line_carries_a_pack_based_suggestion(ana: Any, household: Any, flour: Any) -> None:
    plan(household, flour_recipe(ana, household, amount=150))
    (line,) = queries.grocery_list(household).ingredients
    assert line.suggestion.amount == D(1000) and line.suggestion.expiry == date(2027, 12, 1)


def test_a_level_ingredient_is_listed_once_without_an_amount(
    ana: Any, household: Any, salt: Any
) -> None:
    both = (IngredientInput("Salt", None),)
    plan(household, recipe(ana, household, "A", both))
    plan(household, recipe(ana, household, "B", both))
    (line,) = queries.grocery_list(household).ingredients
    assert (line.label, line.missing, line.needed_for) == ("Salt", None, ("A", "B"))
    assert line.suggestion.level == Level.FULL


def test_always_available_ingredients_never_appear(ana: Any, household: Any, water: Any) -> None:
    plan(household, recipe(ana, household, "Soup", (IngredientInput("Water", D(1000)),)))
    assert queries.grocery_list(household).is_empty


def test_custom_ingredients_are_listed_with_their_own_name(ana: Any, household: Any) -> None:
    from catalog.measures import MeasureType

    inventory_services.create_food(
        actor=ana, household=household, name="Tomato sauce", measure_type=MeasureType.WEIGHT
    )
    plan(household, recipe(ana, household, "Pasta", (IngredientInput("Tomato sauce", D(200)),)))
    (line,) = queries.grocery_list(household).ingredients
    assert (line.label, line.missing) == ("Tomato sauce", D(200))
    assert line.suggestion.amount == D(200)  # no pack size: the shortage itself


def test_done_items_and_items_without_a_recipe_add_nothing(
    ana: Any, household: Any, flour: Any
) -> None:
    r = flour_recipe(ana, household)
    plan(household, r, status=Status.DONE, done_at=timezone.now())
    orphan = plan(household, r)
    r.delete()
    orphan.refresh_from_db()
    assert queries.grocery_list(household).is_empty


def test_another_households_stock_does_not_cover_the_plan(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    stock(marc, other_household, flour, "900")
    plan(household, flour_recipe(ana, household))
    assert queries.grocery_list(household).ingredients[0].missing == D(300)


# --- Running out -----------------------------------------------------------------------------


def level_stock(actor: Any, household: Any, ingredient: Any, level: Level) -> None:
    inventory_services.add_stock(
        actor=actor,
        household=household,
        food=ingredient,
        amount=None,
        level=level,
        location="pantry",
        expiry_date=None,
    )


def test_a_level_ingredient_that_is_out_is_listed_even_if_the_plan_does_not_need_it(
    ana: Any, household: Any, salt: Any
) -> None:
    level_stock(ana, household, salt, Level.OUT)
    result = queries.grocery_list(household)
    assert [line.label for line in result.running_out] == ["Salt"]
    assert result.running_out[0].suggestion.level == Level.FULL


def test_an_ingredient_with_another_lot_that_is_not_out_is_not_running_out(
    ana: Any, household: Any, salt: Any
) -> None:
    level_stock(ana, household, salt, Level.OUT)
    level_stock(ana, household, salt, Level.A_LOT)
    assert queries.grocery_list(household).running_out == ()


def test_an_out_ingredient_the_plan_needs_is_listed_once_under_to_buy(
    ana: Any, household: Any, salt: Any
) -> None:
    level_stock(ana, household, salt, Level.OUT)
    plan(household, recipe(ana, household, "Salty", (IngredientInput("Salt", None),)))
    result = queries.grocery_list(household)
    assert [line.label for line in result.ingredients] == ["Salt"] and result.running_out == ()


# --- Ready meals and tools ---------------------------------------------------------------------


def test_planned_purchases_are_lines_of_the_list_and_done_ones_are_not(
    ana: Any, household: Any, flour: Any
) -> None:
    buy_entry(household, "Pizza", "2")
    done = buy_entry(household, "Old", "1", status=Status.DONE, done_at=timezone.now())
    (line,) = queries.grocery_list(household).ingredients
    assert (line.label, line.missing, line.needed_for, line.text) == (
        "Pizza", D(2), ("Pizza",), "2 portions",
    )  # fmt: skip
    assert done.status == Status.DONE


def test_required_tools_the_household_lacks_are_listed_with_who_needs_them(
    ana: Any, household: Any, flour: Any, pan: Any, pot: Any
) -> None:
    lines = (IngredientInput("Wheat flour", D(1)),)
    plan(
        household,
        recipe(ana, household, "Bread", lines, (ToolInput("Pan", True), ToolInput("Pot", False))),
    )
    plan(
        household,
        recipe(ana, household, "Pie", lines, (ToolInput("Pan", True), ToolInput("Whisk", True))),
    )
    tools = queries.grocery_list(household).tools
    assert [(t.label, t.key, t.needed_for) for t in tools] == [
        ("Pan", "pan", ("Bread", "Pie")),
        ("Whisk", None, ("Pie",)),
    ]


def test_an_owned_tool_is_not_listed(ana: Any, household: Any, flour: Any, pan: Any) -> None:
    inventory_tools.set_tool_owned(actor=ana, household=household, tool=pan, owned=True)
    lines = (IngredientInput("Wheat flour", D(1)),)
    plan(household, recipe(ana, household, "Bread", lines, (ToolInput("Pan", True),)))
    assert queries.grocery_list(household).tools == ()


# --- The signature and the cost --------------------------------------------------------------


def test_the_signature_changes_when_the_list_changes(ana: Any, household: Any, flour: Any) -> None:
    before = queries.grocery_list(household).signature
    plan(household, flour_recipe(ana, household))
    after = queries.grocery_list(household).signature
    assert after != before and queries.grocery_list(household).signature == after
    stock(ana, household, flour, "1000")
    assert queries.grocery_list(household).signature == before


def test_the_number_of_queries_does_not_grow_with_the_plan(
    ana: Any, household: Any, flour: Any, django_assert_max_num_queries: Any
) -> None:
    r = flour_recipe(ana, household)
    for _ in range(12):
        plan(household, r)
    with django_assert_max_num_queries(10):
        queries.grocery_list(household)
