"""Tests for quantity display, expiry status and the shopped-entry suggestions."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import translation

from catalog.measures import LEVELS, Level, MeasureType, StorageLocation
from inventory.defaults import (
    EXPIRING_SOON_DAYS,
    expiry_status,
    format_portions,
    format_quantity,
    level_label,
    suggest_dish,
    suggest_shopped,
)

pytestmark = pytest.mark.unit

TODAY = date(2026, 11, 30)


@pytest.mark.parametrize(
    ("measure", "amount", "expected"),
    [
        (MeasureType.WEIGHT, "300", "300 g"),
        (MeasureType.WEIGHT, "1500", "1.5 kg"),
        (MeasureType.WEIGHT, "1000.000", "1 kg"),
        (MeasureType.WEIGHT, "0.5", "0.5 g"),
        (MeasureType.VOLUME, "250", "250 ml"),
        (MeasureType.VOLUME, "2000", "2 l"),
        (MeasureType.COUNT, "1", "1 piece"),
        (MeasureType.COUNT, "2", "2 pieces"),
        (MeasureType.COUNT, "0.25", "0.25 pieces"),
    ],
)
def test_amounts_are_shown_in_friendly_english_units(
    measure: MeasureType, amount: str, expected: str
) -> None:
    with translation.override("en"):
        assert format_quantity(measure, Decimal(amount), None) == expected


def test_amounts_use_the_decimal_comma_in_french() -> None:
    with translation.override("fr"):
        assert format_quantity(MeasureType.WEIGHT, Decimal("1500"), None) == "1,5 kg"
        assert format_quantity(MeasureType.COUNT, Decimal("2"), None) == "2 pièces"


def test_levels_show_their_words_in_both_languages() -> None:
    with translation.override("en"):
        assert format_quantity(MeasureType.LEVEL, None, Level.A_BIT) == "A bit left"
    with translation.override("fr"):
        labels = {str(level_label(level)) for level in LEVELS}
        assert len(labels) == len(LEVELS)
        assert format_quantity(MeasureType.LEVEL, None, Level.OUT) == "Épuisé"


def test_dish_portions_are_counted_in_portions() -> None:
    with translation.override("en"):
        assert format_portions(Decimal("1")) == "1 portion"
        assert format_portions(Decimal("4")) == "4 portions"
        assert format_portions(Decimal("2.5")) == "2.5 portions"


@pytest.mark.parametrize(
    ("offset", "state"),
    [
        (-10, "expired"),
        (-1, "expired"),
        (0, "soon"),
        (1, "soon"),
        (3, "soon"),
        (4, "ok"),
        (400, "ok"),
    ],
)
def test_expiry_states_around_the_soon_threshold(offset: int, state: str) -> None:
    status = expiry_status(TODAY + timedelta(days=offset), TODAY)
    assert (status.state, status.days) == (state, offset)


def test_no_date_means_no_expiry_state() -> None:
    status = expiry_status(None, TODAY)
    assert (status.state, status.days) == ("none", None)


def test_the_threshold_is_three_days() -> None:
    assert EXPIRING_SOON_DAYS == 3
    assert expiry_status(TODAY + timedelta(days=5), TODAY, soon_days=5).state == "soon"


def suggest(**overrides: object) -> object:
    values: dict[str, object] = {
        "measure_type": MeasureType.WEIGHT,
        "default_location": "pantry",
        "default_shelf_life_days": 365,
        "default_pack_size": Decimal("1000"),
        "today": TODAY,
    }
    values.update(overrides)
    return suggest_shopped(**values)  # type: ignore[arg-type]


def test_a_weight_suggestion_uses_the_pack_size_location_and_shelf_life() -> None:
    suggestion = suggest()
    assert suggestion.amount == Decimal("1000")  # type: ignore[attr-defined]
    assert suggestion.location is StorageLocation.PANTRY  # type: ignore[attr-defined]
    assert suggestion.expiry == TODAY + timedelta(days=365)  # type: ignore[attr-defined]
    assert suggestion.level is None  # type: ignore[attr-defined]


def test_without_a_pack_size_the_amount_is_left_blank_for_weight_and_volume() -> None:
    assert suggest(default_pack_size=None).amount is None  # type: ignore[attr-defined]
    assert suggest(measure_type=MeasureType.VOLUME, default_pack_size=None).amount is None  # type: ignore[attr-defined]


def test_whole_items_default_to_one_when_there_is_no_pack_size() -> None:
    assert suggest(measure_type=MeasureType.COUNT, default_pack_size=None).amount == Decimal(1)  # type: ignore[attr-defined]
    assert suggest(
        measure_type=MeasureType.COUNT, default_pack_size=Decimal("6")
    ).amount == Decimal(6)  # type: ignore[attr-defined]


def test_a_level_suggestion_is_full_and_has_no_amount() -> None:
    suggestion = suggest(measure_type=MeasureType.LEVEL, default_pack_size=None)
    assert (suggestion.level, suggestion.amount) == (Level.FULL, None)  # type: ignore[attr-defined]


def test_without_a_shelf_life_there_is_no_suggested_expiry() -> None:
    assert suggest(default_shelf_life_days=None).expiry is None  # type: ignore[attr-defined]


def test_shelf_life_crosses_month_and_leap_year_ends() -> None:
    assert suggest(default_shelf_life_days=60, today=date(2027, 12, 31)).expiry == date(2028, 2, 29)  # type: ignore[attr-defined]


def test_a_dish_suggestion_is_one_portion_in_the_fridge_with_no_date() -> None:
    suggestion = suggest_dish()
    assert (suggestion.amount, suggestion.location, suggestion.expiry) == (
        Decimal(1),
        StorageLocation.FRIDGE,
        None,
    )
