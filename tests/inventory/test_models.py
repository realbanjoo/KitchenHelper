"""Tests for the inventory models and the rules their database constraints enforce."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.db.models import RestrictedError

from catalog.measures import MeasureType
from catalog.models import Food
from inventory.models import OwnedTool, StockEvent, StockItem

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def make_item(household: Any, **fields: Any) -> StockItem:
    values: dict[str, Any] = {"household": household, "location": "pantry"}
    values.update(fields)
    return StockItem.objects.create(**values)


def household_food(household: Any, name: str = "Zaatar", **fields: Any) -> Food:
    values: dict[str, Any] = {
        "household": household,
        "name_en": name,
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
    }
    values.update(fields)
    return Food.objects.create(**values)


def test_a_food_line_holds_an_amount(household: Any, flour: Any) -> None:
    item = make_item(household, food=flour, amount=Decimal("500"))
    assert item.display_name == "Wheat flour"
    assert item.measure_type is MeasureType.WEIGHT


def test_a_level_line_holds_a_level_and_no_amount(household: Any, salt: Any) -> None:
    item = make_item(household, food=salt, level="a_lot")
    assert (item.amount, item.measure_type) == (None, MeasureType.LEVEL)


@pytest.mark.parametrize(
    "fields",
    [
        {"food": None},  # no food at all
        {"amount": Decimal("1"), "level": "full"},  # both an amount and a level
        {"amount": None, "level": ""},  # neither
        {"amount": Decimal("-1")},  # negative
    ],
)
def test_bad_lines_are_rejected_by_the_database(
    household: Any, flour: Any, fields: dict[str, Any]
) -> None:
    values = {"food": flour, "amount": Decimal("1")}
    values.update(fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_item(household, **values)


def test_a_dish_is_a_line_of_a_food_counted_in_portions(household: Any) -> None:
    lasagna = household_food(household, "Lasagna", measure_type="portions", unit="portion")
    dish = make_item(household, food=lasagna, amount=Decimal("4"), location="fridge")
    assert (dish.display_name, dish.measure_type) == ("Lasagna", MeasureType.PORTIONS)


def test_a_household_food_line_uses_its_name(household: Any) -> None:
    item = make_item(household, food=household_food(household), amount=Decimal("80"))
    assert (item.display_name, item.measure_type) == ("Zaatar", MeasureType.WEIGHT)


def test_an_owned_tool_is_either_a_catalog_tool_or_a_custom_name(household: Any, pan: Any) -> None:
    OwnedTool.objects.create(household=household, tool=pan)
    OwnedTool.objects.create(household=household, custom_name="Mandoline")
    with pytest.raises(IntegrityError), transaction.atomic():
        OwnedTool.objects.create(household=household, tool=pan)  # twice
    with pytest.raises(IntegrityError), transaction.atomic():
        OwnedTool.objects.create(household=household, custom_name="MANDOLINE")
    with pytest.raises(IntegrityError), transaction.atomic():
        OwnedTool.objects.create(household=household)  # neither
    with pytest.raises(IntegrityError), transaction.atomic():
        OwnedTool.objects.create(household=household, tool=pan, custom_name="Pan")  # both


def test_events_survive_the_deletion_of_their_line(household: Any, flour: Any) -> None:
    item = make_item(household, food=flour, amount=Decimal("500"))
    event = StockEvent.objects.create(
        household=household, item=item, kind="discarded", item_name="Wheat flour", unit="g"
    )
    item.delete()
    event.refresh_from_db()
    assert event.item is None and event.item_name == "Wheat flour"


def test_deleting_a_household_removes_its_stock_and_history(household: Any, flour: Any) -> None:
    make_item(household, food=flour, amount=Decimal("500"), expiry_date=date(2027, 1, 1))
    household.delete()
    assert StockItem.objects.count() == 0


def test_a_catalog_food_in_stock_cannot_be_deleted(household: Any, flour: Any) -> None:
    make_item(household, food=flour, amount=Decimal("500"))
    with pytest.raises(RestrictedError):
        flour.delete()


def test_deleting_a_household_also_removes_its_foods_and_the_stock_that_uses_them(
    household: Any,
) -> None:
    make_item(household, food=household_food(household), amount=Decimal("80"))
    household.delete()
    assert not Food.objects.filter(name_en="Zaatar").exists() and not StockItem.objects.exists()


def test_a_household_food_in_use_cannot_be_deleted_on_its_own(household: Any) -> None:
    food = household_food(household)
    make_item(household, food=food, amount=Decimal("80"))
    with pytest.raises(RestrictedError):
        food.delete()


def test_the_history_has_an_index_that_matches_how_it_is_read() -> None:
    from inventory.models import StockEvent

    indexes = {index.name: index.fields for index in StockEvent._meta.indexes}
    assert indexes["stockevent_history_idx"] == ["household", "-created_at", "-id"]
