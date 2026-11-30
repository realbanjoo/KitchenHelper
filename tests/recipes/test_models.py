"""Tests for the recipe models and the rules their database constraints enforce."""

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from inventory.models import CustomIngredient
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def catalog_recipe(**overrides: Any) -> Recipe:
    values: dict[str, Any] = {
        "key": "pancakes",
        "name_en": "Pancakes",
        "name_fr": "Crêpes",
        "servings": 4,
    }
    values.update(overrides)
    return Recipe.objects.create(**values)


def custom_recipe(household: Any, **overrides: Any) -> Recipe:
    values: dict[str, Any] = {"household": household, "name_en": "My cake", "servings": 6}
    values.update(overrides)
    return Recipe.objects.create(**values)


def test_a_catalog_recipe_has_a_key_and_both_names(db: None) -> None:
    recipe = catalog_recipe()
    assert (recipe.is_catalog, recipe.display_name) == (True, "Pancakes")


def test_a_custom_recipe_has_one_name_and_no_key(household: Any) -> None:
    recipe = custom_recipe(household)
    assert (recipe.is_catalog, recipe.key) == (False, None)


@pytest.mark.parametrize(
    "fields",
    [
        {"key": None},  # a catalog recipe without a key
        {"key": ""},
        {"name_fr": ""},  # a catalog recipe needs both names
        {"name_en": ""},
        {"servings": 0},
        {"servings": 101},
    ],
)
def test_bad_catalog_recipes_are_rejected_by_the_database(db: None, fields: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        catalog_recipe(**fields)


@pytest.mark.parametrize(
    "fields",
    [{"key": "mine"}, {"name_en": ""}, {"servings": 0}],
)
def test_bad_custom_recipes_are_rejected_by_the_database(
    household: Any, fields: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        custom_recipe(household, **fields)


def test_catalog_keys_are_unique(db: None) -> None:
    catalog_recipe()
    with pytest.raises(IntegrityError), transaction.atomic():
        catalog_recipe(name_en="Other")


def test_custom_names_are_unique_per_household_ignoring_case(
    household: Any, other_household: Any
) -> None:
    custom_recipe(household)
    custom_recipe(other_household, name_en="my cake")  # another household: fine
    with pytest.raises(IntegrityError), transaction.atomic():
        custom_recipe(household, name_en="MY CAKE")


def test_a_line_points_at_exactly_one_ingredient(household: Any, flour: Any) -> None:
    recipe = custom_recipe(household)
    custom = CustomIngredient.objects.create(
        household=household, name="Zaatar", measure_type="weight", unit="g"
    )
    RecipeIngredient.objects.create(
        recipe=recipe, position=1, ingredient=flour, quantity=Decimal(200)
    )
    RecipeIngredient.objects.create(
        recipe=recipe, position=2, custom_ingredient=custom, quantity=Decimal(5)
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeIngredient.objects.create(recipe=recipe, position=3, quantity=Decimal(1))
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeIngredient.objects.create(
            recipe=recipe, position=3, ingredient=flour, custom_ingredient=custom
        )


def test_a_level_ingredient_line_has_no_amount_and_may_have_a_display_measure(
    household: Any, salt: Any
) -> None:
    recipe = custom_recipe(household)
    line = RecipeIngredient.objects.create(
        recipe=recipe,
        position=1,
        ingredient=salt,
        measure_quantity=Decimal("0.5"),
        measure_en="pot",
    )
    assert line.quantity is None


@pytest.mark.parametrize(
    "fields",
    [
        {"quantity": Decimal("-1")},
        {"measure_quantity": Decimal(1)},  # an amount of the measure without its name
        {"measure_en": "pot"},  # a measure name without its amount
    ],
)
def test_bad_lines_are_rejected(household: Any, flour: Any, fields: dict[str, Any]) -> None:
    recipe = custom_recipe(household)
    values = {"quantity": Decimal(1), **fields}
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeIngredient.objects.create(recipe=recipe, position=1, ingredient=flour, **values)


def test_positions_are_unique_within_a_recipe(household: Any, flour: Any) -> None:
    recipe = custom_recipe(household)
    RecipeIngredient.objects.create(
        recipe=recipe, position=1, ingredient=flour, quantity=Decimal(1)
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeIngredient.objects.create(
            recipe=recipe, position=1, ingredient=flour, quantity=Decimal(2)
        )
    RecipeStep.objects.create(recipe=recipe, position=1, text_en="Mix")
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeStep.objects.create(recipe=recipe, position=1, text_en="Bake")


def test_a_step_needs_some_text(household: Any) -> None:
    recipe = custom_recipe(household)
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeStep.objects.create(recipe=recipe, position=1)


def test_a_tool_line_is_a_catalog_tool_or_a_custom_name(household: Any, pan: Any) -> None:
    recipe = custom_recipe(household)
    RecipeTool.objects.create(recipe=recipe, tool=pan)
    RecipeTool.objects.create(recipe=recipe, custom_name="Mandoline", required=False)
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeTool.objects.create(recipe=recipe, tool=pan)  # twice
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeTool.objects.create(recipe=recipe, custom_name="MANDOLINE")
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeTool.objects.create(recipe=recipe)  # neither
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeTool.objects.create(recipe=recipe, tool=pan, custom_name="Pan")  # both


def test_lines_follow_their_recipe_and_ingredients_in_use_are_protected(
    household: Any, flour: Any
) -> None:
    recipe = custom_recipe(household)
    RecipeIngredient.objects.create(
        recipe=recipe, position=1, ingredient=flour, quantity=Decimal(1)
    )
    with pytest.raises(ProtectedError):
        flour.delete()
    recipe.delete()
    assert RecipeIngredient.objects.count() == 0
    flour.delete()  # no longer in use


def test_deleting_a_household_removes_its_recipes_but_not_the_catalog(
    household: Any,
) -> None:
    custom_recipe(household)
    catalog_recipe()
    household.delete()
    assert list(Recipe.objects.values_list("key", flat=True)) == ["pancakes"]
