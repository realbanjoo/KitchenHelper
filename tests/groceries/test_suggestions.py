"""Tests for the suggested purchase: a pack-size multiple, a place and an expiry."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from catalog.measures import Level, MeasureType, StorageLocation
from groceries.suggestions import suggest_purchase

pytestmark = pytest.mark.unit

D = Decimal
TODAY = date(2026, 12, 1)


def suggest(measure: MeasureType, missing: str, pack: str | None, life: int | None = None):
    return suggest_purchase(
        measure_type=measure,
        missing=D(missing) if missing != "-" else None,
        default_location="pantry",
        default_shelf_life_days=life,
        default_pack_size=D(pack) if pack else None,
        today=TODAY,
    )


@pytest.mark.parametrize(
    ("missing", "pack", "expected"),
    [
        ("150", "1000", "1000"),
        ("1000", "1000", "1000"),
        ("1200", "1000", "2000"),
        ("1", "250", "250"),
    ],
)
def test_the_smallest_number_of_packs_that_covers_the_shortage(
    missing: str, pack: str, expected: str
) -> None:
    assert suggest(MeasureType.WEIGHT, missing, pack).amount == D(expected)


def test_without_a_pack_size_the_shortage_is_rounded_up_to_a_whole_unit() -> None:
    assert suggest(MeasureType.WEIGHT, "150", None).amount == D(150)
    assert suggest(MeasureType.WEIGHT, "150.250", None).amount == D(151)
    assert suggest(MeasureType.COUNT, "2.5", None).amount == D(3)
    assert suggest(MeasureType.VOLUME, "0.5", None).amount == D(1)


def test_counts_use_the_pack_size_too() -> None:
    assert suggest(MeasureType.COUNT, "7", "6").amount == D(12)


def test_a_level_ingredient_is_bought_as_full_with_no_amount() -> None:
    suggestion = suggest(MeasureType.LEVEL, "-", None)
    assert (suggestion.amount, suggestion.level) == (None, Level.FULL)


def test_place_and_expiry_come_from_the_catalog_defaults() -> None:
    suggestion = suggest(MeasureType.WEIGHT, "150", "1000", life=10)
    assert suggestion.location == StorageLocation.PANTRY
    assert suggestion.expiry == TODAY + timedelta(days=10)
    assert suggest(MeasureType.WEIGHT, "150", "1000").expiry is None
