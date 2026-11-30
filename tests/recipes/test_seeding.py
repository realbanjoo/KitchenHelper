"""Tests for loading catalog recipes from the four files, after ingredients and tools."""

import shutil
from pathlib import Path
from typing import Any

import pytest

from catalog.github_source import DirectorySource
from catalog.models import Ingredient
from catalog.seeding import seed_catalog
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

STARTER = Path(__file__).resolve().parents[2] / "starter-catalog"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A writable copy of the starter files, to damage on purpose."""
    target = tmp_path / "catalog"
    shutil.copytree(STARTER, target)
    return target


def edit(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / f"{name}.csv"
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def recipes_report(folder: Path) -> Any:
    report = seed_catalog(DirectorySource(folder))
    assert report.failure is None, report.failure
    return next(d for d in report.datasets if d.name == "recipes")


def test_the_starter_recipes_load_with_all_their_lines() -> None:
    report = seed_catalog(DirectorySource(STARTER))
    recipes = next(d for d in report.datasets if d.name == "recipes")
    assert (recipes.added, recipes.existing, recipes.invalid) == (12, 0, ())
    assert Recipe.objects.filter(household__isnull=True).count() == 12
    assert RecipeIngredient.objects.count() == 102
    assert RecipeStep.objects.count() == 44
    assert RecipeTool.objects.count() == 57


def test_the_report_line_says_how_many_recipes_were_added() -> None:
    report = seed_catalog(DirectorySource(STARTER))
    assert "recipes: 12 added, 0 already there, 0 invalid rows" in report.lines()


def test_a_second_run_changes_nothing(folder: Path) -> None:
    recipes_report(folder)
    again = recipes_report(folder)
    assert (again.added, again.existing) == (0, 12)
    assert RecipeIngredient.objects.count() == 102


def test_level_lines_have_no_amount_and_display_measures_are_kept() -> None:
    seed_catalog(DirectorySource(STARTER))
    salt_lines = RecipeIngredient.objects.filter(ingredient__key="salt")
    assert salt_lines.exists() and all(line.quantity is None for line in salt_lines)
    assert RecipeIngredient.objects.filter(measure_quantity__isnull=False).exists()


def test_an_unknown_ingredient_drops_only_its_recipe_and_is_reported(folder: Path) -> None:
    edit(
        folder,
        "recipe_ingredients",
        "spaghetti_bolognese,pasta,400",
        "spaghetti_bolognese,not_a_thing,400",
    )
    report = recipes_report(folder)
    assert (report.added, len(report.invalid)) == (11, 1)
    assert report.invalid[0].field == "recipe_ingredients.csv:ingredient_key"
    assert "not_a_thing" in report.invalid[0].message
    assert not Recipe.objects.filter(key="spaghetti_bolognese").exists()
    assert Recipe.objects.filter(key="ratatouille").exists()


def test_an_unknown_tool_drops_its_recipe(folder: Path) -> None:
    edit(folder, "recipe_tools", "spaghetti_bolognese,knife,true", "spaghetti_bolognese,sword,true")
    report = recipes_report(folder)
    assert (report.added, report.invalid[0].field) == (11, "recipe_tools.csv:tool_key")


def test_an_amount_on_a_level_ingredient_or_a_missing_amount_is_reported(folder: Path) -> None:
    edit(
        folder, "recipe_ingredients", "spaghetti_bolognese,pasta,400", "spaghetti_bolognese,salt,5"
    )
    report = recipes_report(folder)
    assert report.invalid and report.invalid[0].field == "recipe_ingredients.csv:quantity"
    assert not Recipe.objects.filter(key="spaghetti_bolognese").exists()


def test_a_missing_amount_on_a_measured_ingredient_is_reported(folder: Path) -> None:
    edit(
        folder, "recipe_ingredients", "spaghetti_bolognese,pasta,400", "spaghetti_bolognese,pasta,"
    )
    report = recipes_report(folder)
    assert report.invalid[0].field == "recipe_ingredients.csv:quantity"


def test_an_existing_recipe_is_never_overwritten_but_missing_lines_are_filled(folder: Path) -> None:
    seed_catalog(DirectorySource(STARTER))  # load the ingredients and tools first
    Recipe.objects.all().delete()
    mine = Recipe.objects.create(
        key="ratatouille", name_en="Edited", name_fr="Modifiée", servings=2
    )
    report = recipes_report(folder)
    mine.refresh_from_db()
    assert (mine.name_en, mine.servings) == ("Edited", 2)
    assert report.existing == 1 and report.added == 11
    assert mine.ingredients.exists() and mine.steps.exists() and mine.tools.exists()
    count = mine.ingredients.count()
    recipes_report(folder)
    assert mine.ingredients.count() == count


def test_a_broken_recipe_leaves_nothing_half_written(folder: Path) -> None:
    edit(folder, "recipe_steps", "ratatouille,2,", "ratatouille,9,")  # steps no longer 1, 2, 3...
    recipes_report(folder)
    assert not Recipe.objects.filter(key="ratatouille").exists()
    assert not RecipeIngredient.objects.filter(recipe__key="ratatouille").exists()


def test_water_and_other_always_available_ingredients_are_allowed_in_recipes() -> None:
    seed_catalog(DirectorySource(STARTER))
    water = Ingredient.objects.get(key="water")
    assert RecipeIngredient.objects.filter(ingredient=water).exists()


def test_a_missing_recipe_file_stops_seeding_and_names_the_file(folder: Path) -> None:
    (folder / "recipe_steps.csv").unlink()
    report = seed_catalog(DirectorySource(folder))
    assert report.failure is not None and "recipe_steps.csv" in report.failure
    assert Ingredient.objects.exists()  # the earlier files were loaded
    assert not Recipe.objects.exists()


def test_a_file_with_missing_columns_names_the_file(folder: Path) -> None:
    (folder / "recipe_tools.csv").write_text("recipe_key,tool\nx,y\n", encoding="utf-8")
    report = seed_catalog(DirectorySource(folder))
    assert report.failure is not None and "recipe_tools.csv" in report.failure
