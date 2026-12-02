"""The food migration: the catalog survives, household data that cannot be converted is removed."""

from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

BEFORE = [
    ("catalog", "0002_ingredient_aisle"),
    ("inventory", "0007_customingredient_aisle"),
    ("recipes", "0001_initial"),
    ("plans", "0001_initial"),
]


def migrate(targets: list[tuple[str, str]]) -> Any:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets).apps


def test_the_catalog_survives_and_household_data_is_removed() -> None:
    old = migrate(BEFORE)
    household_model = old.get_model("households", "Household")
    ingredient_model = old.get_model("catalog", "Ingredient")
    custom_model = old.get_model("inventory", "CustomIngredient")
    stock_model = old.get_model("inventory", "StockItem")
    dish_model = old.get_model("inventory", "KnownDish")
    recipe_model = old.get_model("recipes", "Recipe")
    line_model = old.get_model("recipes", "RecipeIngredient")
    plan_model = old.get_model("plans", "PlanEntry")

    household = household_model.objects.create(name="Casa")
    flour = ingredient_model.objects.create(
        key="flour", name_en="Flour", name_fr="Farine", measure_type="weight", unit="g",
        default_location="pantry", aisle="pantry",
    )  # fmt: skip
    sauce = custom_model.objects.create(
        household=household, name="Sauce", measure_type="weight", unit="g"
    )
    stock_model.objects.create(
        household=household, kind="ingredient", ingredient=flour, amount=5, location="pantry"
    )
    stock_model.objects.create(
        household=household, kind="dish", name="Lasagne", amount=2, location="fridge"
    )
    dish_model.objects.create(household=household, name="Lasagne")
    recipe = recipe_model.objects.create(household=household, name_en="Pasta", servings=2)
    line_model.objects.create(recipe=recipe, position=1, ingredient=flour, quantity=100)
    line_model.objects.create(recipe=recipe, position=2, custom_ingredient=sauce, quantity=50)
    plan_model.objects.create(
        household=household, kind="cook", recipe=recipe, title="Pasta", servings=2
    )
    plan_model.objects.create(household=household, kind="bought", title="Pizza", servings=2)
    bread = recipe_model.objects.create(household=household, name_en="Bread", servings=2)
    line_model.objects.create(recipe=bread, position=1, ingredient=flour, quantity=300)
    plan_model.objects.create(
        household=household, kind="cook", recipe=bread, title="Bread", servings=2
    )
    flour_id = flour.pk

    new = migrate(
        [(app, name) for app, name in MigrationExecutor(connection).loader.graph.leaf_nodes()]
    )

    food_model = new.get_model("catalog", "Food")
    kept = food_model.objects.get(pk=flour_id)
    assert (kept.key, kept.name_fr, kept.household_id, kept.aisle) == (
        "flour",
        "Farine",
        None,
        "pantry",
    )
    assert new.get_model("inventory", "StockItem").objects.count() == 0
    # A recipe that used a custom ingredient goes whole, with its plan item; the others stay.
    recipes = new.get_model("recipes", "Recipe").objects.all()
    assert [recipe.name_en for recipe in recipes] == ["Bread"]
    lines = new.get_model("recipes", "RecipeIngredient").objects.all()
    assert [(line.food_id, line.position) for line in lines] == [(flour_id, 1)]
    plan = new.get_model("plans", "PlanEntry").objects.all()
    assert [(entry.kind, entry.title) for entry in plan] == [("cook", "Bread")]
