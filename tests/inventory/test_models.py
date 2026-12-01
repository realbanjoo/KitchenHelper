"""Tests for the inventory models and the rules their database constraints enforce."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, RestrictedError

from catalog.measures import MeasureType
from inventory.models import (
    CustomIngredient,
    KnownDish,
    OwnedTool,
    StockEvent,
    StockItem,
    StockKind,
)

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def make_item(household: Any, **fields: Any) -> StockItem:
    values: dict[str, Any] = {
        "household": household,
        "kind": StockKind.INGREDIENT,
        "location": "pantry",
    }
    values.update(fields)
    return StockItem.objects.create(**values)


def test_an_ingredient_line_holds_an_amount(household: Any, flour: Any) -> None:
    item = make_item(household, ingredient=flour, amount=Decimal("500"))
    assert item.display_name == "Wheat flour"
    assert item.measure_type is MeasureType.WEIGHT


def test_a_level_line_holds_a_level_and_no_amount(household: Any, salt: Any) -> None:
    item = make_item(household, ingredient=salt, level="a_lot")
    assert (item.amount, item.measure_type) == (None, MeasureType.LEVEL)


@pytest.mark.parametrize(
    "fields",
    [
        {"ingredient": None},  # no ingredient at all
        {"amount": Decimal("1"), "level": "full"},  # both an amount and a level
        {"amount": None, "level": ""},  # neither
        {"amount": Decimal("-1")},  # negative
        {"amount": Decimal("1"), "name": "Soup"},  # an ingredient line with a dish name
    ],
)
def test_bad_ingredient_lines_are_rejected_by_the_database(
    household: Any, flour: Any, fields: dict[str, Any]
) -> None:
    values = {"ingredient": flour, "amount": Decimal("1")}
    values.update(fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_item(household, **values)


def test_a_line_cannot_point_at_two_ingredients(household: Any, flour: Any) -> None:
    custom = CustomIngredient.objects.create(
        household=household, name="Zaatar", measure_type="weight", unit="g"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        make_item(household, ingredient=flour, custom_ingredient=custom, amount=Decimal("1"))


def test_a_dish_has_a_name_and_portions_and_no_ingredient(household: Any, flour: Any) -> None:
    dish = make_item(
        household, kind=StockKind.DISH, name="Lasagna", amount=Decimal("4"), location="fridge"
    )
    assert (dish.display_name, dish.measure_type) == ("Lasagna", MeasureType.COUNT)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_item(household, kind=StockKind.DISH, name="", amount=Decimal("1"))
    with pytest.raises(IntegrityError), transaction.atomic():
        make_item(
            household, kind=StockKind.DISH, name="Soup", ingredient=flour, amount=Decimal("1")
        )


def test_a_custom_ingredient_line_uses_the_custom_name(household: Any) -> None:
    custom = CustomIngredient.objects.create(
        household=household, name="Zaatar", measure_type="weight", unit="g"
    )
    item = make_item(household, custom_ingredient=custom, amount=Decimal("80"))
    assert (item.display_name, item.measure_type) == ("Zaatar", MeasureType.WEIGHT)


def test_custom_names_are_unique_per_household_ignoring_case(
    household: Any, other_household: Any
) -> None:
    CustomIngredient.objects.create(
        household=household, name="Zaatar", measure_type="weight", unit="g"
    )
    CustomIngredient.objects.create(  # the same name in another household is fine
        household=other_household, name="zaatar", measure_type="weight", unit="g"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        CustomIngredient.objects.create(
            household=household, name="ZAATAR", measure_type="volume", unit="ml"
        )


def test_a_custom_ingredient_gets_the_unit_of_its_measure_type() -> None:
    custom = CustomIngredient(name="Chili oil", measure_type="volume", unit="wrong")
    with pytest.raises(ValidationError):
        custom.full_clean(exclude=["household"])
    custom.unit = "ml"
    custom.full_clean(exclude=["household"])


def test_known_dishes_are_unique_per_household_ignoring_case(household: Any) -> None:
    KnownDish.objects.create(household=household, name="Pad thai")
    with pytest.raises(IntegrityError), transaction.atomic():
        KnownDish.objects.create(household=household, name="PAD THAI")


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
    item = make_item(household, ingredient=flour, amount=Decimal("500"))
    event = StockEvent.objects.create(
        household=household, item=item, kind="discarded", item_name="Wheat flour", unit="g"
    )
    item.delete()
    event.refresh_from_db()
    assert event.item is None and event.item_name == "Wheat flour"


def test_deleting_a_household_removes_its_stock_and_history(household: Any, flour: Any) -> None:
    make_item(household, ingredient=flour, amount=Decimal("500"), expiry_date=date(2027, 1, 1))
    household.delete()
    assert StockItem.objects.count() == 0


def test_a_catalog_ingredient_in_stock_cannot_be_deleted(household: Any, flour: Any) -> None:
    make_item(household, ingredient=flour, amount=Decimal("500"))
    with pytest.raises(ProtectedError):
        flour.delete()


def test_deleting_a_household_also_removes_stock_that_uses_its_custom_ingredients(
    household: Any,
) -> None:
    custom = CustomIngredient.objects.create(
        household=household, name="Zaatar", measure_type="weight", unit="g"
    )
    make_item(household, custom_ingredient=custom, amount=Decimal("80"))
    household.delete()
    assert not CustomIngredient.objects.exists() and not StockItem.objects.exists()


def test_a_custom_ingredient_in_use_cannot_be_deleted_on_its_own(household: Any) -> None:
    custom = CustomIngredient.objects.create(
        household=household, name="Zaatar", measure_type="weight", unit="g"
    )
    make_item(household, custom_ingredient=custom, amount=Decimal("80"))
    with pytest.raises(RestrictedError):
        custom.delete()


def test_the_history_has_an_index_that_matches_how_it_is_read() -> None:
    from inventory.models import StockEvent

    indexes = {index.name: index.fields for index in StockEvent._meta.indexes}
    assert indexes["stockevent_history_idx"] == ["household", "-created_at", "-id"]
