"""Tests for taking an ingredient out of stock across lines, and for prepared dishes."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from catalog.measures import MeasureType
from households.errors import PermissionDeniedError
from inventory import consume, removal, services
from inventory.errors import InvalidQuantityError
from inventory.models import EventKind, StockEvent, StockItem
from recipes.models import Recipe
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


def line(
    actor: Any, household: Any, ingredient: Any, amount: str, expiry: date | None
) -> StockItem:
    return services.add_stock(
        actor=actor,
        household=household,
        food=ingredient,
        amount=D(amount),
        level=None,
        location="pantry",
        expiry_date=expiry,
    )


def amounts(household: Any, ingredient: Any) -> list[Decimal]:
    rows = StockItem.objects.filter(household=household, food=ingredient)
    return [row.amount or D(0) for row in rows.order_by("expiry_date", "id")]


def take(
    actor: Any, household: Any, ingredient: Any, amount: str, **extra: Any
) -> consume.Consumed:
    return consume.consume_food(
        actor=actor, household=household, food=ingredient, amount=D(amount), **extra
    )


# --- Taking an ingredient across lines -------------------------------------------------------


def test_the_earliest_expiring_line_is_used_first(ana: Any, household: Any, flour: Any) -> None:
    line(ana, household, flour, "500", date(2027, 3, 1))
    line(ana, household, flour, "500", date(2027, 1, 1))
    result = take(ana, household, flour, "300")
    assert (result.taken, result.missing) == (D(300), D(0))
    assert amounts(household, flour) == [D(200), D(500)]


def test_a_need_larger_than_one_line_spills_into_the_next_and_removes_the_emptied_line(
    ana: Any, household: Any, flour: Any
) -> None:
    line(ana, household, flour, "200", date(2027, 1, 1))
    line(ana, household, flour, "500", date(2027, 3, 1))
    result = take(ana, household, flour, "350")
    assert result.taken == D(350)
    assert amounts(household, flour) == [D(350)]
    events = StockEvent.objects.filter(household=household, kind=EventKind.USED)
    assert sorted(event.amount or D(0) for event in events) == [D(150), D(200)]


def test_lines_without_a_date_are_used_last(ana: Any, household: Any, flour: Any) -> None:
    line(ana, household, flour, "500", None)
    line(ana, household, flour, "500", date(2027, 6, 1))
    take(ana, household, flour, "100")
    dated = StockItem.objects.get(household=household, expiry_date=date(2027, 6, 1))
    undated = StockItem.objects.get(household=household, expiry_date=None)
    assert (dated.amount, undated.amount) == (D(400), D(500))


def test_asking_for_more_than_exists_takes_everything_and_reports_the_rest(
    ana: Any, household: Any, flour: Any
) -> None:
    line(ana, household, flour, "200", date(2027, 1, 1))
    result = take(ana, household, flour, "500")
    assert (result.taken, result.missing) == (D(200), D(300))
    assert amounts(household, flour) == []


def test_with_no_stock_nothing_is_taken_and_no_event_is_logged(
    ana: Any, household: Any, flour: Any
) -> None:
    result = take(ana, household, flour, "500")
    assert (result.taken, result.missing) == (D(0), D(500))
    assert not StockEvent.objects.filter(household=household).exists()


def test_another_households_stock_is_never_touched(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    line(marc, other_household, flour, "500", date(2027, 1, 1))
    result = take(ana, household, flour, "100")
    assert result.missing == D(100)
    assert amounts(other_household, flour) == [D(500)]


def test_a_household_food_is_used_the_same_way(ana: Any, household: Any) -> None:
    sauce = services.create_food(
        actor=ana, household=household, name="Tomato sauce", measure_type=MeasureType.WEIGHT
    )
    services.add_stock(
        actor=ana,
        household=household,
        food=sauce,
        amount=D(400),
        level=None,
        location="fridge",
        expiry_date=date(2027, 1, 5),
    )
    result = take(ana, household, sauce, "150")
    assert result.taken == D(150)
    assert StockItem.objects.get(household=household).amount == D(250)


def test_accepted_default_is_written_on_the_events(ana: Any, household: Any, flour: Any) -> None:
    line(ana, household, flour, "500", date(2027, 1, 1))
    take(ana, household, flour, "100", accepted_default=True)
    event = StockEvent.objects.get(household=household, kind=EventKind.USED)
    assert event.accepted_default is True and event.actor == ana


def test_always_available_ingredients_take_nothing(ana: Any, household: Any, water: Any) -> None:
    result = take(ana, household, water, "500")
    assert (result.taken, result.missing) == (D(0), D(0))
    assert not StockEvent.objects.filter(household=household).exists()


@pytest.mark.parametrize("amount", ["0", "-5"])
def test_unusable_amounts_are_refused(ana: Any, household: Any, flour: Any, amount: str) -> None:
    with pytest.raises(InvalidQuantityError):
        take(ana, household, flour, amount)


def test_level_ingredients_are_refused_here(ana: Any, household: Any, salt: Any) -> None:
    with pytest.raises(InvalidQuantityError):
        take(ana, household, salt, "5")


def test_outsiders_cannot_consume(marc: Any, household: Any, flour: Any) -> None:
    with pytest.raises(PermissionDeniedError):
        take(marc, household, flour, "5")


# --- Prepared dishes -------------------------------------------------------------------------


@pytest.fixture
def stew(db: None) -> Recipe:
    return Recipe.objects.create(
        **recipe_output(), key="stew", name_en="Lentil stew", name_fr="Ragoût", servings=8
    )


def prepared(actor: Any, household: Any, recipe: Recipe, **extra: Any) -> StockItem:
    values: dict[str, Any] = {
        "actor": actor,
        "household": household,
        "recipe": recipe,
        "food": recipe.output_food,
        "amount": D(4),
        "location": "fridge",
        "expiry_date": date(2027, 1, 4),
    }
    values.update(extra)
    return consume.add_prepared(**values)


def test_a_prepared_dish_records_its_recipe_and_is_logged_as_prepared(
    ana: Any, household: Any, stew: Recipe
) -> None:
    item = prepared(ana, household, stew)
    assert (item.food.is_portions, item.source_recipe, item.amount) == (True, stew, D(4))
    event = StockEvent.objects.get(household=household)
    assert event.kind == EventKind.PREPARED and event.amount == D(4)


def test_prepared_food_is_stock_of_the_food_the_recipe_makes(
    ana: Any, household: Any, stew: Recipe
) -> None:
    first = prepared(ana, household, stew)
    second = prepared(ana, household, stew)  # a new line of the same food
    assert first.food == second.food == stew.output_food
    assert first.pk != second.pk and first.food.measure_type == "portions"


def test_a_food_that_cannot_be_made_is_refused(
    ana: Any, household: Any, stew: Recipe, salt: Any, water: Any
) -> None:
    for food in (salt, water):
        with pytest.raises(InvalidQuantityError):
            prepared(ana, household, stew, food=food, amount=D(1))


def test_another_households_food_cannot_be_stored(
    ana: Any, marc: Any, household: Any, other_household: Any, stew: Recipe
) -> None:
    theirs = services.create_food(
        actor=marc, household=other_household, name="Secret", measure_type=MeasureType.WEIGHT
    )
    with pytest.raises(InvalidQuantityError):
        prepared(ana, household, stew, food=theirs, amount=D(5))


@pytest.mark.parametrize("portions", ["0", "-1"])
def test_prepared_portions_must_be_positive(
    ana: Any, household: Any, stew: Recipe, portions: str
) -> None:
    with pytest.raises(InvalidQuantityError):
        prepared(ana, household, stew, amount=D(portions))


def test_prepared_dishes_need_a_real_place(ana: Any, household: Any, stew: Recipe) -> None:
    with pytest.raises(InvalidQuantityError):
        prepared(ana, household, stew, location="attic")


def test_outsiders_cannot_store_prepared_dishes(marc: Any, household: Any, stew: Recipe) -> None:
    with pytest.raises(PermissionDeniedError):
        prepared(marc, household, stew)


def test_splitting_a_prepared_dish_keeps_its_recipe_on_both_parts(
    ana: Any, household: Any, stew: Recipe
) -> None:
    item = prepared(ana, household, stew)
    removal.move_stock(
        actor=ana,
        household=household,
        item=item,
        location="freezer",
        expiry_date=date(2027, 4, 1),
        portions=D(1),
    )
    assert StockItem.objects.filter(household=household, source_recipe=stew).count() == 2


def test_deleting_a_recipe_keeps_its_prepared_dishes(
    ana: Any, household: Any, stew: Recipe
) -> None:
    item = prepared(ana, household, stew)
    stew.delete()
    item.refresh_from_db()
    assert item.source_recipe is None and item.amount == D(4)
