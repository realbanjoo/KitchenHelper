"""Tests for seeding the catalog from CSV files and the seed_catalog command."""

import logging
import shutil
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
import responses
from django.core.management import CommandError, call_command

from catalog.csv_io import INGREDIENT_COLUMNS
from catalog.github_source import DirectorySource
from catalog.models import Ingredient, Tool
from catalog.seeding import seed_catalog

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

STARTER = Path(__file__).resolve().parents[2] / "starter-catalog"


def run_command(*args: str) -> str:
    out = StringIO()
    call_command("seed_catalog", *args, stdout=out, stderr=out)
    return out.getvalue()


def write_empty_recipe_files(folder: Path) -> None:
    """The four recipe files with only their header rows (a catalog without recipes yet)."""
    headers = {
        "recipes": "key,name_en,name_fr,servings,prep_minutes,cook_minutes,keeps_days",
        "recipe_ingredients": (
            "recipe_key,ingredient_key,quantity,measure_quantity,measure_en,measure_fr,"
            "note_en,note_fr"
        ),
        "recipe_steps": "recipe_key,step,text_en,text_fr",
        "recipe_tools": "recipe_key,tool_key,required",
    }
    for name, header in headers.items():
        (folder / f"{name}.csv").write_text(header + "\n", encoding="utf-8")


def test_the_starter_folder_seeds_ingredients_and_tools() -> None:
    report = seed_catalog(DirectorySource(STARTER))
    assert report.failure is None
    assert Ingredient.objects.count() >= 100
    assert Tool.objects.count() >= 20
    assert [dataset.name for dataset in report.datasets] == ["ingredients", "tools", "recipes"]
    assert all(dataset.invalid == () for dataset in report.datasets)


def test_the_recipe_files_in_the_folder_do_not_affect_ingredient_and_tool_seeding() -> None:
    assert (STARTER / "recipes.csv").exists()
    report = seed_catalog(DirectorySource(STARTER))
    assert report.failure is None


def test_seeding_twice_adds_nothing_the_second_time() -> None:
    seed_catalog(DirectorySource(STARTER))
    total = Ingredient.objects.count()
    second = seed_catalog(DirectorySource(STARTER))
    assert Ingredient.objects.count() == total
    assert second.datasets[0].added == 0
    assert second.datasets[0].existing == total


def test_seeding_never_overwrites_an_admins_edits() -> None:
    seed_catalog(DirectorySource(STARTER))
    Ingredient.objects.filter(key="flour").update(default_shelf_life_days=7, name_en="Plain flour")
    seed_catalog(DirectorySource(STARTER))
    flour = Ingredient.objects.get(key="flour")
    assert (flour.default_shelf_life_days, flour.name_en) == (7, "Plain flour")


def test_a_new_row_in_the_source_is_added_on_the_next_run(tmp_path: Path) -> None:
    shutil.copytree(STARTER, tmp_path / "cat")
    seed_catalog(DirectorySource(tmp_path / "cat"))
    with (tmp_path / "cat" / "tools.csv").open("a", encoding="utf-8") as handle:
        handle.write("wok,Wok,Wok\n")
    report = seed_catalog(DirectorySource(tmp_path / "cat"))
    assert report.datasets[1].added == 1
    assert Tool.objects.filter(key="wok").exists()


def test_invalid_rows_are_reported_and_valid_rows_are_still_added(tmp_path: Path) -> None:
    header = ",".join(INGREDIENT_COLUMNS[:-1])
    (tmp_path / "ingredients.csv").write_text(
        f"{header}\nflour,Flour,Farine,weight,g,pantry,365,1000,false\nbad,Bad,Mauvais,weight,g,attic,1,1,false\n",
        encoding="utf-8",
    )
    (tmp_path / "tools.csv").write_text("key,name_en,name_fr\npan,Pan,Poêle\n", encoding="utf-8")
    write_empty_recipe_files(tmp_path)
    report = seed_catalog(DirectorySource(tmp_path))
    assert report.failure is None
    assert report.datasets[0].added == 1
    assert [(e.line, e.field) for e in report.datasets[0].invalid] == [(3, "default_location")]
    assert not Ingredient.objects.filter(key="bad").exists()


def test_a_missing_file_is_reported_and_earlier_files_stay(tmp_path: Path) -> None:
    shutil.copy(STARTER / "ingredients.csv", tmp_path / "ingredients.csv")
    report = seed_catalog(DirectorySource(tmp_path))
    assert report.failure is not None
    assert "tools.csv" in report.failure
    assert Ingredient.objects.exists()
    assert not Tool.objects.exists()


def test_a_file_with_missing_columns_is_reported_as_a_failure(tmp_path: Path) -> None:
    (tmp_path / "ingredients.csv").write_text("key,name_en\nflour,Flour\n", encoding="utf-8")
    report = seed_catalog(DirectorySource(tmp_path))
    assert report.failure is not None
    assert "name_fr" in report.failure


def test_the_report_can_be_printed_as_lines() -> None:
    lines = seed_catalog(DirectorySource(STARTER)).lines()
    assert any(line.startswith("ingredients:") for line in lines)
    assert any(line.startswith("tools:") for line in lines)


# --- The command ----------------------------------------------------------------------------


def test_the_command_says_so_when_no_source_is_configured(settings: Any) -> None:
    settings.CATALOG_DIR = ""
    settings.CATALOG_GITHUB_REPO = ""
    assert "no catalog source configured" in run_command()


def test_the_command_seeds_from_a_local_folder(settings: Any) -> None:
    settings.CATALOG_DIR = str(STARTER)
    output = run_command()
    assert "ingredients:" in output
    assert Ingredient.objects.exists()


def test_a_failure_does_not_stop_the_command_by_default(settings: Any, tmp_path: Path) -> None:
    settings.CATALOG_DIR = str(tmp_path)
    assert "failed" in run_command().lower()


def test_strict_mode_turns_a_failure_into_an_error(settings: Any, tmp_path: Path) -> None:
    settings.CATALOG_DIR = str(tmp_path)
    with pytest.raises(CommandError):
        run_command("--strict")


@responses.activate
def test_the_token_never_appears_in_output_or_logs(
    settings: Any, caplog: pytest.LogCaptureFixture
) -> None:
    token = "github_pat_example_token_value_123"
    settings.CATALOG_DIR = ""
    settings.CATALOG_GITHUB_REPO = "acme/catalog"
    settings.CATALOG_GITHUB_PATH = ""
    settings.CATALOG_GITHUB_REF = ""
    settings.CATALOG_GITHUB_TOKEN = token
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/catalog/contents/ingredients.csv",
        status=401,
    )
    with caplog.at_level(logging.DEBUG):
        output = run_command()
    assert token not in output
    assert token not in caplog.text
    assert "token" in output


def test_the_command_names_a_local_folder_as_its_source(settings: Any) -> None:
    settings.CATALOG_DIR = str(STARTER)
    assert f"Catalog source: folder {STARTER}" in run_command()


@responses.activate
def test_the_command_names_the_github_repository_but_never_the_token(settings: Any) -> None:
    settings.CATALOG_DIR = ""
    settings.CATALOG_GITHUB_REPO = "acme/catalog"
    settings.CATALOG_GITHUB_PATH = ""
    settings.CATALOG_GITHUB_REF = ""
    settings.CATALOG_GITHUB_TOKEN = "github_pat_secret_value_123"
    for name in ("ingredients.csv", "tools.csv"):
        url = f"https://api.github.com/repos/acme/catalog/contents/{name}"
        responses.add(responses.GET, url, body=(STARTER / name).read_text(), status=200)
    output = run_command()
    assert "Catalog source: GitHub acme/catalog" in output
    assert "github_pat_secret_value_123" not in output


def test_the_seed_command_prints_the_recipes_line(settings: Any) -> None:
    settings.CATALOG_DIR = str(STARTER)
    assert "recipes: 12 added, 0 already there, 0 invalid rows" in run_command()


def test_a_failed_seed_says_why_in_the_log_not_only_that_it_failed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    shutil.copy(STARTER / "ingredients.csv", tmp_path / "ingredients.csv")
    with caplog.at_level(logging.WARNING):
        report = seed_catalog(DirectorySource(tmp_path))
    assert report.failure is not None
    stopped = [r.getMessage() for r in caplog.records if "stopped" in r.getMessage()]
    assert stopped and "tools.csv" in stopped[0] and "tools.csv" in report.failure


def test_the_command_logs_the_reason_when_seeding_fails(
    settings: Any, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    settings.CATALOG_DIR = str(tmp_path)
    with caplog.at_level(logging.WARNING):
        call_command("seed_catalog", stdout=StringIO(), stderr=StringIO())
    failed = [r.getMessage() for r in caplog.records if "seeding failed" in r.getMessage()]
    assert failed and "ingredients.csv" in failed[0]


def test_seeding_fills_a_missing_aisle_but_never_overwrites_a_chosen_one() -> None:
    seed_catalog(DirectorySource(STARTER))
    Ingredient.objects.filter(key="milk").update(aisle="other")  # seeded before aisles existed
    Ingredient.objects.filter(key="flour").update(aisle="drinks")  # chosen by an admin
    seed_catalog(DirectorySource(STARTER))
    assert Ingredient.objects.get(key="milk").aisle == "dairy_eggs"
    assert Ingredient.objects.get(key="flour").aisle == "drinks"
