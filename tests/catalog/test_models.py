"""Tests for the ingredient and tool tables."""

from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import translation

from catalog.models import Ingredient, Tool

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def make_ingredient(**overrides: Any) -> Ingredient:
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
    return Ingredient(**fields)


def test_a_valid_ingredient_is_saved_and_shown_by_its_english_name() -> None:
    ingredient = make_ingredient()
    ingredient.full_clean()
    ingredient.save()
    assert str(ingredient) == "Wheat flour"


def test_the_name_follows_the_language() -> None:
    ingredient = make_ingredient()
    assert ingredient.name_for("fr") == "Farine de blé"
    assert ingredient.name_for("en") == "Wheat flour"
    with translation.override("fr"):
        assert ingredient.display_name == "Farine de blé"


def test_the_unit_must_match_the_measure_type() -> None:
    with pytest.raises(ValidationError) as error:
        make_ingredient(unit="ml").full_clean()
    assert "unit" in error.value.message_dict


@pytest.mark.parametrize(
    "overrides", [{"measure_type": "level", "unit": "level"}, {"always_available": True}]
)
def test_level_and_always_available_ingredients_have_no_pack_size(
    overrides: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError) as error:
        make_ingredient(**overrides).full_clean()
    assert "default_pack_size" in error.value.message_dict


def test_both_names_are_required_in_forms() -> None:
    with pytest.raises(ValidationError) as error:
        make_ingredient(name_fr="").full_clean()
    assert "name_fr" in error.value.message_dict


def test_both_names_are_required_in_the_database() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_ingredient(name_en="").save()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_ingredient(key="other", name_fr="").save()


def test_the_key_is_unique() -> None:
    make_ingredient().save()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_ingredient(name_en="Other").save()


def test_the_key_looks_like_a_slug() -> None:
    with pytest.raises(ValidationError) as error:
        make_ingredient(key="Bad Key!").full_clean()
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
