"""The recipe output migrations: household recipes get a portions food, catalog recipes go."""

from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

BEFORE = [
    ("catalog", "0004_food_households_and_portions"),
    ("recipes", "0002_recipe_lines_use_food"),
    ("plans", "0001_initial"),
]
AFTER = [("recipes", "0005_recipe_output_required"), ("plans", "0001_initial")]


def migrate(targets: list[tuple[str, str]]) -> Any:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets).apps


def test_household_recipes_get_a_portions_food_and_catalog_recipes_are_removed() -> None:
    old = migrate(BEFORE)
    household = old.get_model("households", "Household").objects.create(name="Casa")
    recipe_model = old.get_model("recipes", "Recipe")
    food_model = old.get_model("catalog", "Food")
    plan_model = old.get_model("plans", "PlanEntry")

    shipped = recipe_model.objects.create(
        key="omelette", name_en="Omelette", name_fr="Omelette", servings=2
    )
    plan_model.objects.create(
        household=household, kind="cook", recipe=shipped, title="O", servings=2
    )
    recipe_model.objects.create(household=household, name_en="Pasta", servings=3)
    clash = recipe_model.objects.create(household=household, name_en="Soup", servings=4)
    food_model.objects.create(
        household=household, name_en="Soup", measure_type="weight", unit="g",
        default_location="fridge",
    )  # fmt: skip
    assert clash.pk

    new = migrate(AFTER)
    recipes = new.get_model("recipes", "Recipe").objects
    assert not recipes.filter(household__isnull=True).exists()
    assert not new.get_model("plans", "PlanEntry").objects.exists()
    pasta = recipes.get(name_en="Pasta")
    assert (pasta.output_food.name_en, pasta.output_food.measure_type) == ("Pasta", "portions")
    assert pasta.output_amount == 3
    soup = recipes.get(name_en="Soup")
    assert soup.output_food.name_en == "Soup (dish)" and soup.output_amount == 4
