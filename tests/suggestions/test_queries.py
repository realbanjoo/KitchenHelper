"""Use soon: expiring stock the plan does not use, and what to cook or eat with it."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone, translation

from catalog.measures import Level
from inventory import services as inventory_services
from plans.models import Kind, Status
from recipes.services import IngredientInput
from suggestions import queries
from tests.groceries.helpers import plan, recipe, stock

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


def days(n: int) -> date:
    return TODAY + timedelta(days=n)


def soon(household: Any) -> Any:
    return queries.use_soon(household)


# --- Expiring stock ---


@pytest.mark.parametrize(("offset", "listed"), [(-1, False), (0, True), (3, True), (4, False)])
def test_the_window_is_today_to_three_days(
    ana: Any, household: Any, milk: Any, offset: int, listed: bool
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(offset))
    result = soon(household)
    assert (result is not None) is listed


def test_two_lines_of_one_ingredient_are_added_up_with_the_earliest_date(
    ana: Any, household: Any, milk: Any
) -> None:
    stock(ana, household, milk, "500", expiry_date=days(2))
    stock(ana, household, milk, "300", expiry_date=days(1))
    (item,) = soon(household).items
    assert item.amount_text == "800 ml" and item.when == "tomorrow"


def test_level_items_count_unless_they_are_out_and_other_households_do_not(
    ana: Any, marc: Any, household: Any, other_household: Any, salt: Any, milk: Any
) -> None:
    inventory_services.add_stock(
        actor=ana, household=household, food=salt, amount=None, level=Level.FULL,
        location="pantry", expiry_date=days(1),
    )  # fmt: skip
    stock(marc, other_household, milk, "500", expiry_date=days(1))
    assert [item.label for item in soon(household).items] == ["Salt"]


def test_always_available_ingredients_are_never_listed(
    ana: Any, household: Any, water: Any
) -> None:
    assert soon(household) is None


def test_nothing_expiring_gives_no_card(ana: Any, household: Any, milk: Any) -> None:
    stock(ana, household, milk, "500", expiry_date=days(30))
    assert soon(household) is None


# --- What the plan uses ---


def test_an_expiring_ingredient_the_plan_does_not_use_is_flagged(
    ana: Any, household: Any, milk: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(2))
    (item,) = soon(household).items
    assert item.status == "unused" and "nothing in your plan uses it" in item.note


def test_a_plan_that_uses_part_leaves_the_rest_flagged(ana: Any, household: Any, milk: Any) -> None:
    stock(ana, household, milk, "800", expiry_date=days(2))
    plan(household, recipe(ana, household, "Crepes", (IngredientInput("Milk", D(500)),)))
    (item,) = soon(household).items
    assert item.status == "partly" and "300 ml" in item.note


def test_a_plan_that_uses_it_all_is_not_flagged(ana: Any, household: Any, milk: Any) -> None:
    stock(ana, household, milk, "800", expiry_date=days(2))
    plan(household, recipe(ana, household, "Crepes", (IngredientInput("Milk", D(800)),)))
    assert soon(household) is None


def test_done_items_use_nothing(ana: Any, household: Any, milk: Any) -> None:
    stock(ana, household, milk, "800", expiry_date=days(2))
    plan(
        household,
        recipe(ana, household, "Crepes", (IngredientInput("Milk", D(800)),)),
        status=Status.DONE,
        done_at=timezone.now(),
    )
    assert soon(household).items[0].status == "unused"


# --- Ideas ---


def test_ideas_rank_by_expiring_ingredients_used_then_missing_then_name(
    ana: Any, household: Any, milk: Any, onion: Any, flour: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    stock(ana, household, onion, "3", expiry_date=days(2))
    recipe(
        ana, household, "Zesty", (IngredientInput("Milk", D(100)), IngredientInput("Onion", D(1)))
    )
    recipe(ana, household, "Plain milk", (IngredientInput("Milk", D(100)),))
    recipe(
        ana,
        household,
        "Milk and flour",
        (IngredientInput("Milk", D(100)), IngredientInput("Wheat flour", D(100))),
    )
    recipe(ana, household, "Unrelated", (IngredientInput("Wheat flour", D(100)),))
    ideas = soon(household).ideas
    assert [idea.label for idea in ideas] == ["Zesty", "Plain milk", "Milk and flour"]
    assert [idea.missing for idea in ideas] == [0, 0, 1]
    assert ideas[0].uses == ("Milk", "Onion") or set(ideas[0].uses) == {"Milk", "Onion"}


def test_a_recipe_already_planned_is_not_suggested(ana: Any, household: Any, milk: Any) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    planned = recipe(ana, household, "Crepes", (IngredientInput("Milk", D(100)),))
    recipe(ana, household, "Custard", (IngredientInput("Milk", D(100)),))
    plan(household, planned)
    assert [idea.label for idea in soon(household).ideas] == ["Custard"]


def test_ideas_are_limited_to_five_and_never_show_another_households_recipes(
    ana: Any, marc: Any, household: Any, other_household: Any, milk: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    for number in range(7):
        recipe(ana, household, f"Dish {number}", (IngredientInput("Milk", D(10)),))
    recipe(marc, other_household, "Secret", (IngredientInput("Milk", D(10)),))
    labels = [idea.label for idea in soon(household).ideas]
    assert len(labels) == 5 and "Secret" not in labels


def test_ideas_are_named_in_the_current_language(ana: Any, household: Any, milk: Any) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    recipe(ana, household, "Custard", (IngredientInput("Milk", D(10)),))
    with translation.override("fr"):
        result = soon(household)
    assert result.items[0].label == "Lait" and result.ideas[0].uses == ("Lait",)


def test_only_limits_the_card_to_one_ingredient(
    ana: Any, household: Any, milk: Any, onion: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    stock(ana, household, onion, "3", expiry_date=days(1))
    recipe(ana, household, "Custard", (IngredientInput("Milk", D(10)),))
    recipe(ana, household, "Onion soup", (IngredientInput("Onion", D(2)),))
    key = f"f:{milk.pk}"
    result = queries.use_soon(household, only=key)
    assert [item.label for item in result.items] == ["Milk"]
    assert [idea.label for idea in result.ideas] == ["Custard"]
    assert result.only_label == "Milk"
    assert queries.use_soon(household, only="forged").only_label == ""  # ignored


# --- Prepared dishes ---


def test_an_expiring_dish_is_offered(ana: Any, household: Any) -> None:
    inventory_services.add_dish(
        actor=ana, household=household, name="Lasagne", portions=D(2), location="fridge",
        expiry_date=days(1),
    )  # fmt: skip
    (shown,) = soon(household).dishes
    assert shown.name == "Lasagne" and shown.when == "tomorrow"


def test_a_fixed_number_of_queries(
    ana: Any, household: Any, milk: Any, onion: Any, django_assert_max_num_queries: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    stock(ana, household, onion, "3", expiry_date=days(1))
    for number in range(20):
        recipe(ana, household, f"Dish {number}", (IngredientInput("Milk", D(10)),))
    with django_assert_max_num_queries(12):
        assert soon(household) is not None


def test_a_level_ingredient_shows_its_real_level_not_full(
    ana: Any, household: Any, salt: Any
) -> None:
    inventory_services.add_stock(
        actor=ana, household=household, food=salt, amount=None, level=Level.A_BIT,
        location="pantry", expiry_date=days(1),
    )  # fmt: skip
    assert soon(household).items[0].amount_text == "A bit left"


def test_the_card_reports_every_flagged_key_and_dish_even_when_limited(
    ana: Any, household: Any, milk: Any, onion: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    stock(ana, household, onion, "3", expiry_date=days(1))
    result = queries.use_soon(household, only=f"f:{milk.pk}")
    assert result.keys == {f"f:{milk.pk}", f"f:{onion.pk}"} and len(result.items) == 1


def test_an_idea_counts_food_a_planned_meal_prep_will_make(
    ana: Any, household: Any, milk: Any, flour: Any
) -> None:
    from catalog.models import Food
    from recipes import services as recipe_services
    from recipes.services import RecipeInput

    Food.objects.create(
        key="cooked_rice", name_en="Cooked rice", name_fr="Riz cuit", measure_type="weight",
        unit="g", default_location="fridge",
    )  # fmt: skip
    stock(ana, household, milk, "800", expiry_date=days(1))
    batch = recipe_services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "Rice batch", 4, None, None, None, (IngredientInput("Wheat flour", D(10)),), (), (),
            output_food="Cooked rice", output_amount=D(600),
        ),
    )  # fmt: skip
    pudding = recipe(
        ana,
        household,
        "Rice pudding",
        (IngredientInput("Milk", D(200)), IngredientInput("Cooked rice", D(150))),
    )
    (idea,) = soon(household).ideas
    assert (idea.recipe, idea.missing) == (pudding, 1)  # the rice is still missing
    plan(household, batch, kind=Kind.PREP)
    (idea,) = soon(household).ideas
    assert (idea.recipe, idea.missing) == (pudding, 0)


def test_the_pictures_of_the_ideas_need_no_extra_queries(
    ana: Any, household: Any, milk: Any, django_assert_num_queries: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=days(1))
    for number in range(5):
        recipe(ana, household, f"Dish {number}", (IngredientInput("Milk", D(10)),))
    ideas = soon(household).ideas
    with django_assert_num_queries(0):
        assert len([idea.recipe.output_food for idea in ideas]) == 5
