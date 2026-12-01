"""Tests for applying parsed catalog rows to the database."""

from decimal import Decimal

import pytest

from catalog.csv_io import IngredientRow, ToolRow
from catalog.models import Ingredient, Tool
from catalog.services import (
    apply_ingredients,
    apply_tools,
    ingredient_rows_from_db,
    tool_rows_from_db,
)

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def row(key: str = "flour", **overrides: object) -> IngredientRow:
    fields: dict[str, object] = {
        "key": key,
        "name_en": "Wheat flour",
        "name_fr": "Farine de blé",
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
        "default_shelf_life_days": 365,
        "default_pack_size": Decimal("1000"),
        "always_available": False,
        "aisle": "other",
    }
    fields.update(overrides)
    return IngredientRow(**fields)  # type: ignore[arg-type]


def test_new_ingredients_are_created() -> None:
    result = apply_ingredients([row("flour"), row("sugar", name_en="Sugar")], update_existing=False)
    assert (result.created, result.updated, result.skipped) == (2, 0, 0)
    assert Ingredient.objects.count() == 2


def test_existing_ingredients_are_left_alone_unless_updates_are_requested() -> None:
    apply_ingredients([row()], update_existing=False)
    result = apply_ingredients([row(default_shelf_life_days=5)], update_existing=False)
    assert (result.created, result.updated, result.skipped) == (0, 0, 1)
    assert Ingredient.objects.get(key="flour").default_shelf_life_days == 365


def test_existing_ingredients_are_updated_when_requested() -> None:
    apply_ingredients([row()], update_existing=False)
    result = apply_ingredients(
        [row(default_shelf_life_days=5, name_en="Flour")], update_existing=True
    )
    assert (result.created, result.updated, result.skipped) == (0, 1, 0)
    flour = Ingredient.objects.get(key="flour")
    assert (flour.default_shelf_life_days, flour.name_en) == (5, "Flour")


def test_tools_follow_the_same_rules() -> None:
    first = apply_tools([ToolRow("pan", "Pan", "Poêle")], update_existing=False)
    second = apply_tools([ToolRow("pan", "Skillet", "Poêle")], update_existing=False)
    third = apply_tools([ToolRow("pan", "Skillet", "Poêle")], update_existing=True)
    assert (first.created, second.skipped, third.updated) == (1, 1, 1)
    assert Tool.objects.get(key="pan").name_en == "Skillet"


def test_database_rows_can_be_turned_back_into_rows() -> None:
    apply_ingredients([row("b"), row("a")], update_existing=False)
    apply_tools([ToolRow("pot", "Pot", "Casserole")], update_existing=False)
    assert [r.key for r in ingredient_rows_from_db()] == ["a", "b"]
    assert ingredient_rows_from_db()[0] == row("a")
    assert tool_rows_from_db() == [ToolRow("pot", "Pot", "Casserole")]


def test_updating_from_a_file_without_an_aisle_column_keeps_the_aisles() -> None:
    from catalog.csv_io import parse_ingredients
    from catalog.models import Ingredient
    from catalog.services import apply_ingredients

    header = (
        "key,name_en,name_fr,measure_type,unit,default_location,"
        "default_shelf_life_days,default_pack_size"
    )
    Ingredient.objects.create(
        key="flour", name_en="Flour", name_fr="Farine", measure_type="weight", unit="g",
        default_location="pantry", aisle="pantry",
    )  # fmt: skip
    text = f"{header}\nflour,Plain flour,Farine,weight,g,pantry,365,1000\n"
    apply_ingredients(parse_ingredients(text).rows, update_existing=True)
    flour = Ingredient.objects.get(key="flour")
    assert (flour.name_en, flour.aisle) == ("Plain flour", "pantry")
