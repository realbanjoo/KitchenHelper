"""Tests for scaling a recipe's amounts to a different number of servings."""

from decimal import Decimal

import pytest

from catalog.measures import MeasureType
from recipes.scaling import MAX_SERVINGS, clamp_servings, scale_amount, tidy_amount

pytestmark = pytest.mark.unit

D = Decimal


@pytest.mark.parametrize(
    ("amount", "base", "wanted", "expected"),
    [
        ("400", 4, 3, "300"),
        ("400", 4, 8, "800"),
        ("1", 4, 1, "0.25"),
        ("1", 3, 1, "0.333"),
        ("450", 4, 3, "337.5"),
        ("0.001", 4, 1, "0.000"),
        ("0", 4, 9, "0"),
    ],
)
def test_amounts_scale_with_the_servings_using_exact_decimals(
    amount: str, base: int, wanted: int, expected: str
) -> None:
    assert scale_amount(D(amount), base, wanted) == D(expected)


@pytest.mark.parametrize("base", [0, -1])
def test_a_recipe_without_servings_cannot_be_scaled(base: int) -> None:
    with pytest.raises(ValueError, match="serving"):
        scale_amount(D(1), base, 2)


@pytest.mark.parametrize(
    ("measure", "amount", "expected"),
    [
        (MeasureType.WEIGHT, "337.5", "338"),
        (MeasureType.WEIGHT, "1750", "1750"),
        (MeasureType.WEIGHT, "20", "20"),
        (MeasureType.WEIGHT, "4.0", "4"),
        (MeasureType.WEIGHT, "3.25", "3.3"),
        (MeasureType.VOLUME, "249.6", "250"),
        (MeasureType.COUNT, "0.333", "0.25"),
        (MeasureType.COUNT, "0.4", "0.5"),
        (MeasureType.COUNT, "1.5", "1.5"),
        (MeasureType.COUNT, "2.9", "3"),
        (MeasureType.COUNT, "0.05", "0.25"),
    ],
)
def test_amounts_are_tidied_for_reading(measure: MeasureType, amount: str, expected: str) -> None:
    assert tidy_amount(measure, D(amount)) == D(expected)


def test_a_display_measure_is_tidied_like_whole_items() -> None:
    assert tidy_amount(MeasureType.COUNT, D("4.5")) == D("4.5")
    assert tidy_amount(MeasureType.COUNT, D("0.3")) == D("0.25")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("6", 6),
        ("1", 1),
        (str(MAX_SERVINGS), MAX_SERVINGS),
        (None, 4),
        ("", 4),
        ("abc", 4),
        ("0", 4),
        ("-3", 4),
        (str(MAX_SERVINGS + 1), 4),
        ("²", 4),
        ("2.5", 4),
        ("99999999999999999999", 4),
        ("9" * 5000, 4),
    ],
)
def test_the_servings_from_the_address_are_clamped_to_something_sensible(
    raw: str | None, expected: int
) -> None:
    assert clamp_servings(raw, default=4) == expected


def test_a_tiny_weight_is_never_shown_as_zero() -> None:
    from catalog.measures import MeasureType

    assert tidy_amount(MeasureType.WEIGHT, Decimal("0.005")) == Decimal("0.1")


def test_a_scaled_amount_never_exceeds_what_stock_and_the_cook_form_can_hold() -> None:
    from recipes.scaling import MAX_SCALED_AMOUNT, scale_amount

    assert scale_amount(Decimal("9999999"), 1, 100) == MAX_SCALED_AMOUNT == Decimal("9999999.999")
    assert scale_amount(Decimal("250"), 4, 8) == Decimal("500")
