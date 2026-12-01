"""Tests for the stock forms: decimal commas, per-type fields and bad input."""

from datetime import date
from decimal import Decimal

import pytest
from django.utils import translation

from catalog.measures import Level, MeasureType, StorageLocation
from inventory.defaults import Suggestion, is_default
from inventory.forms import (
    CustomIngredientForm,
    DiscardForm,
    DishForm,
    MoveForm,
    StockEntryForm,
    UseForm,
)

pytestmark = pytest.mark.unit

GOOD = {"amount": "500", "location": "pantry", "expiry_date": "2027-01-31"}


def entry(
    data: dict[str, str], measure: MeasureType = MeasureType.WEIGHT, **kw: object
) -> StockEntryForm:
    return StockEntryForm(data, measure_type=measure, **kw)  # type: ignore[arg-type]


def test_an_amount_ingredient_shows_an_amount_and_no_level() -> None:
    assert list(entry({}).fields) == ["amount", "location", "expiry_date"]


def test_a_level_ingredient_shows_a_level_and_no_amount() -> None:
    form = entry({}, MeasureType.LEVEL)
    assert list(form.fields) == ["level", "location", "expiry_date"]


def test_the_edit_form_also_has_a_note() -> None:
    assert list(entry({}, include_note=True).fields)[-1] == "note"


def test_a_good_entry_is_cleaned_to_typed_values() -> None:
    form = entry(GOOD)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["amount"] == Decimal("500")
    assert form.cleaned_data["level"] is None
    assert form.cleaned_data["expiry_date"] == date(2027, 1, 31)


def test_a_level_entry_is_cleaned_to_a_level() -> None:
    form = entry({"level": "a_bit", "location": "pantry"}, MeasureType.LEVEL)
    assert form.is_valid(), form.errors
    assert (form.cleaned_data["level"], form.cleaned_data["amount"]) == (Level.A_BIT, None)


def test_french_users_can_type_a_decimal_comma() -> None:
    with translation.override("fr"):
        form = entry({**GOOD, "amount": "1,5"})
        assert form.is_valid(), form.errors
    assert form.cleaned_data["amount"] == Decimal("1.5")


@pytest.mark.parametrize("amount", ["", "abc", "0", "-3", "1.2345", "12345678"])
def test_bad_amounts_are_refused(amount: str) -> None:
    assert not entry({**GOOD, "amount": amount}).is_valid()


@pytest.mark.parametrize(
    "data", [{"location": "attic"}, {"expiry_date": "2027-13-45"}, {"location": ""}]
)
def test_bad_places_and_dates_are_refused(data: dict[str, str]) -> None:
    assert not entry({**GOOD, **data}).is_valid()


def test_the_expiry_date_is_optional_and_may_be_in_the_past() -> None:
    assert entry({**GOOD, "expiry_date": ""}).is_valid()
    assert entry({**GOOD, "expiry_date": "2001-01-01"}).is_valid()


def test_initial_values_come_from_a_suggestion() -> None:
    suggestion = Suggestion(
        Decimal("1000"),
        None,
        __import__("catalog.measures", fromlist=["x"]).StorageLocation.PANTRY,
        date(2027, 1, 1),
    )
    form = entry({}, initial_from=suggestion)
    assert form.initial == {
        "amount": Decimal("1000"),
        "location": "pantry",
        "expiry_date": date(2027, 1, 1),
    }


def test_the_use_form_needs_a_positive_amount_but_a_level_item_needs_none() -> None:
    assert UseForm({"amount": "200"}, measure_type=MeasureType.WEIGHT).is_valid()
    assert not UseForm({"amount": "0"}, measure_type=MeasureType.WEIGHT).is_valid()
    assert list(UseForm({}, measure_type=MeasureType.LEVEL).fields) == []


def test_the_move_form_takes_a_place_a_date_and_optional_portions() -> None:
    form = MoveForm(
        {"location": "freezer", "expiry_date": "2027-06-01", "portions": ""},
        measure_type=MeasureType.WEIGHT,
    )
    assert form.is_valid() and form.cleaned_data["portions"] is None
    assert "portions" not in MoveForm({}, measure_type=MeasureType.LEVEL).fields


def test_the_discard_form_takes_an_optional_known_reason() -> None:
    assert DiscardForm({"reason": "spoiled"}).is_valid()
    assert not DiscardForm({"reason": "because"}).is_valid()
    assert DiscardForm({"reason": ""}).is_valid()  # a reason is optional
    assert DiscardForm({}).is_valid()


def test_the_dish_form_needs_a_name_and_portions() -> None:
    good = {"name": " Pad thai ", "portions": "2", "location": "fridge", "expiry_date": ""}
    form = DishForm(good)
    assert form.is_valid() and form.cleaned_data["name"] == "Pad thai"
    assert not DishForm({**good, "name": "  "}).is_valid()
    assert not DishForm({**good, "portions": "0"}).is_valid()


def test_the_custom_ingredient_form_uses_plain_language_types() -> None:
    form = CustomIngredientForm(
        {
            "name": "Zaatar",
            "measure_type": "weight",
            "default_location": "pantry",
            "shelf_life_days": "",
        }
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["measure_type"] is MeasureType.WEIGHT
    assert not CustomIngredientForm(
        {"name": "x", "measure_type": "mass", "default_location": "pantry"}
    ).is_valid()


def test_defaults_are_recognised_only_when_nothing_was_changed() -> None:
    suggestion = Suggestion(Decimal("1000"), None, StorageLocation.PANTRY, date(2027, 1, 1))
    same = {
        "amount": Decimal("1000.000"),
        "level": None,
        "location": "pantry",
        "expiry_date": date(2027, 1, 1),
    }
    assert is_default(suggestion, **same)
    assert not is_default(suggestion, **{**same, "amount": Decimal("900")})
    assert not is_default(suggestion, **{**same, "location": "fridge"})
    assert not is_default(suggestion, **{**same, "expiry_date": None})
