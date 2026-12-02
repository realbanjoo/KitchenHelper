"""Tests for the quantity model: measure types, units, levels and quantities."""

import dataclasses
from decimal import Decimal

import pytest

from catalog.measures import (
    LEVELS,
    UNIT_FOR,
    Level,
    MeasureType,
    Quantity,
    StorageLocation,
    step_down,
)

pytestmark = pytest.mark.unit


def test_each_measure_type_has_exactly_one_unit() -> None:
    assert dict(UNIT_FOR) == {
        MeasureType.WEIGHT: "g",
        MeasureType.VOLUME: "ml",
        MeasureType.COUNT: "item",
        MeasureType.PORTIONS: "portion",
        MeasureType.LEVEL: "level",
    }


def test_storage_locations_are_the_four_fixed_ones() -> None:
    assert [location.value for location in StorageLocation] == [
        "fridge",
        "freezer",
        "cellar",
        "pantry",
    ]


def test_a_weight_has_an_amount_and_the_gram_unit() -> None:
    quantity = Quantity(MeasureType.WEIGHT, amount=Decimal("250"))
    assert (quantity.amount, quantity.unit) == (Decimal("250"), "g")


def test_counts_may_be_fractions() -> None:
    assert Quantity(MeasureType.COUNT, amount=Decimal("0.25")).amount == Decimal("0.25")


def test_a_level_quantity_carries_a_level_and_no_number() -> None:
    quantity = Quantity(MeasureType.LEVEL, level=Level.A_BIT)
    assert (quantity.level, quantity.amount, quantity.unit) == (Level.A_BIT, None, "level")


@pytest.mark.parametrize(
    ("measure_type", "amount", "level"),
    [
        (MeasureType.WEIGHT, None, None),
        (MeasureType.VOLUME, Decimal("-1"), None),
        (MeasureType.WEIGHT, Decimal("1.2345"), None),
        (MeasureType.WEIGHT, Decimal("NaN"), None),
        (MeasureType.WEIGHT, Decimal("Infinity"), None),
        (MeasureType.WEIGHT, Decimal("5"), Level.FULL),
        (MeasureType.LEVEL, Decimal("1"), Level.FULL),
        (MeasureType.LEVEL, None, None),
    ],
)
def test_invalid_combinations_are_refused(
    measure_type: MeasureType, amount: Decimal | None, level: Level | None
) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - the message differs per case
        Quantity(measure_type, amount=amount, level=level)


def test_a_quantity_cannot_be_changed_after_it_is_made() -> None:
    quantity = Quantity(MeasureType.WEIGHT, amount=Decimal("100"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        quantity.amount = Decimal("200")  # type: ignore[misc]


def test_levels_run_from_full_to_out() -> None:
    assert LEVELS == (Level.FULL, Level.A_LOT, Level.A_BIT, Level.ALMOST_EMPTY, Level.OUT)


def test_stepping_down_moves_one_level_and_stops_at_out() -> None:
    assert [step_down(level) for level in LEVELS] == [
        Level.A_LOT,
        Level.A_BIT,
        Level.ALMOST_EMPTY,
        Level.OUT,
        Level.OUT,
    ]
