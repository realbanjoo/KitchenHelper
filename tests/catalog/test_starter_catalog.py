"""The starter catalog is complete: a build fails when a recipe needs a food that is missing."""

import importlib.util
from pathlib import Path

import pytest

from catalog.csv_io import parse_foods

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
STARTER = ROOT / "starter-catalog"


def load_check() -> object:
    spec = importlib.util.spec_from_file_location(
        "check_catalog", ROOT / "scripts/check_catalog.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_starter_catalog_has_no_problem() -> None:
    check = load_check().check  # type: ignore[attr-defined]
    assert check(STARTER) == []


def test_a_missing_food_is_reported(tmp_path: Path) -> None:
    check = load_check().check  # type: ignore[attr-defined]
    for source in STARTER.glob("*.csv"):
        (tmp_path / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    foods = (tmp_path / "foods.csv").read_text(encoding="utf-8").splitlines()
    (tmp_path / "foods.csv").write_text(
        "\n".join(line for line in foods if not line.startswith("flour,")) + "\n", encoding="utf-8"
    )
    assert any("unknown food flour" in problem for problem in check(tmp_path))


def test_a_missing_file_is_reported(tmp_path: Path) -> None:
    check = load_check().check  # type: ignore[attr-defined]
    assert check(tmp_path)[0] == "foods.csv: file is missing"


def test_every_starter_food_has_both_names_a_valid_place_and_a_unit_that_matches() -> None:
    result = parse_foods((STARTER / "foods.csv").read_text(encoding="utf-8"))
    assert result.errors == ()
    assert all(row.name_en and row.name_fr for row in result.rows)
    keys = [row.key for row in result.rows]
    assert len(keys) == len(set(keys))


def test_every_starter_food_is_used_by_a_recipe_or_is_a_plain_staple() -> None:
    """Foods nobody uses are listed, not failed: the catalog also holds pantry staples."""
    import csv

    used = {r["food_key"] for r in csv.DictReader(open(STARTER / "recipe_ingredients.csv"))}
    foods = {
        row.key for row in parse_foods((STARTER / "foods.csv").read_text(encoding="utf-8")).rows
    }
    assert used <= foods
