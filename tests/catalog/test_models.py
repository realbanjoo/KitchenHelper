"""Tests for the food and tool tables."""

from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import translation

from catalog.models import Food, Tool

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def make_food(**overrides: Any) -> Food:
    fields: dict[str, Any] = {
        "key": "flour",
        "name_en": "Wheat flour",
        "name_fr": "Farine de blé",
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
        "default_shelf_life_days": 365,
        "default_pack_size": Decimal("1000"),
    }
    fields.update(overrides)
    return Food(**fields)


def test_a_valid_food_is_saved_and_shown_by_its_english_name() -> None:
    food = make_food()
    food.full_clean()
    food.save()
    assert str(food) == "Wheat flour"


def test_the_name_follows_the_language() -> None:
    food = make_food()
    assert food.name_for("fr") == "Farine de blé"
    assert food.name_for("en") == "Wheat flour"
    with translation.override("fr"):
        assert food.display_name == "Farine de blé"


def test_the_unit_must_match_the_measure_type() -> None:
    with pytest.raises(ValidationError) as error:
        make_food(unit="ml").full_clean()
    assert "unit" in error.value.message_dict


@pytest.mark.parametrize(
    "overrides", [{"measure_type": "level", "unit": "level"}, {"always_available": True}]
)
def test_level_and_always_available_foods_have_no_pack_size(
    overrides: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError) as error:
        make_food(**overrides).full_clean()
    assert "default_pack_size" in error.value.message_dict


def test_both_names_are_required_in_forms() -> None:
    with pytest.raises(ValidationError) as error:
        make_food(name_fr="").full_clean()
    assert "catalog_food_has_key_and_both_names" in str(error.value)


def test_both_names_are_required_in_the_database() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_food(name_en="").save()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_food(key="other", name_fr="").save()


def test_the_key_is_unique() -> None:
    make_food().save()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_food(name_en="Other").save()


def test_the_key_looks_like_a_slug() -> None:
    with pytest.raises(ValidationError) as error:
        make_food(key="Bad Key!").full_clean()
    assert "key" in error.value.message_dict


def test_tools_need_both_names_and_a_unique_key() -> None:
    Tool.objects.create(key="pan", name_en="Pan", name_fr="Poêle")
    with pytest.raises(IntegrityError), transaction.atomic():
        Tool.objects.create(key="pan", name_en="Pan 2", name_fr="Poêle 2")
    with pytest.raises(IntegrityError), transaction.atomic():
        Tool.objects.create(key="pot", name_en="Pot", name_fr="")
    assert Tool(key="pan", name_en="Pan", name_fr="Poêle").name_for("fr") == "Poêle"


def test_aisles_are_declared_in_shopping_walk_order() -> None:
    from catalog.models import AISLE_ORDER, Aisle

    assert AISLE_ORDER[0] == "produce" and AISLE_ORDER[-1] == "other"
    assert len(set(AISLE_ORDER)) == len(Aisle.values) == 8


# --- Foods of a household ---


def household_food(household: Any, name: str = "Zaatar", **overrides: Any) -> Food:
    values: dict[str, Any] = {
        "household": household,
        "name_en": name,
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
    }
    values.update(overrides)
    return Food(**values)


@pytest.mark.django_db
def test_a_household_food_has_one_name_and_no_key(household: Any) -> None:
    food = household_food(household)
    food.full_clean()
    food.save()
    assert (food.key, food.name_fr, food.is_catalog) == (None, "", False)
    assert food.name_for("fr") == food.name_for("en") == "Zaatar"


@pytest.mark.django_db
def test_a_household_food_cannot_have_a_key_or_be_nameless(household: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        household_food(household, key="zaatar").save()
    with pytest.raises(IntegrityError), transaction.atomic():
        household_food(household, name="").save()


@pytest.mark.django_db
def test_household_food_names_are_unique_per_household_ignoring_case(
    household: Any, other_household: Any
) -> None:
    household_food(household, "Zaatar").save()
    with pytest.raises(IntegrityError), transaction.atomic():
        household_food(household, "zaatar").save()
    household_food(other_household, "Zaatar").save()  # another household may use the name


@pytest.mark.django_db
def test_a_catalog_food_needs_a_key_and_both_names() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Food(
            key=None, name_en="A", name_fr="B", measure_type="weight", unit="g",
            default_location="pantry",
        ).save()  # fmt: skip


@pytest.mark.django_db
def test_portions_is_a_measure_with_its_own_unit(household: Any) -> None:
    food = household_food(household, "Lasagne", measure_type="portions", unit="portion")
    food.full_clean()
    assert food.is_portions
    with pytest.raises(ValidationError):
        household_food(household, "Pie", measure_type="portions", unit="g").full_clean()


@pytest.mark.django_db
def test_visible_foods_are_the_catalog_and_the_households_own(
    household: Any, other_household: Any
) -> None:
    from catalog.models import visible_foods

    catalog = make_food()
    catalog.save()
    mine = household_food(household, "Mine")
    mine.save()
    household_food(other_household, "Theirs").save()
    assert set(Food.objects.filter(visible_foods(household))) == {catalog, mine}
