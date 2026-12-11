"""One rule for food names: stored keys, no case, no accents, one space."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from catalog import lookup
from catalog.models import Food
from core.i18n import normalize
from inventory import services
from inventory.errors import DuplicateNameError
from tests.factories import saved_household_food

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

CASES = json.loads(Path(__file__).parents[1].joinpath("data/name_cases.json").read_text())
FOODS_JS = Path(__file__).parents[2] / "core/static/core/foods.js"


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["text"] or "empty")
def test_python_normalizes_the_shared_cases(case: dict[str, str]) -> None:
    assert normalize(case["text"]) == case["key"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_rule_gives_the_same_keys() -> None:
    source = FOODS_JS.read_text()
    start = source.index("function normalize(")
    end = source.index("\n  }\n", start) + 4
    script = (
        source[start:end]
        + f"\nconsole.log(JSON.stringify({json.dumps(CASES)}.map(c => normalize(c.text))));"
    )
    out = subprocess.run(  # noqa: S603 - fixed argument list, no user input
        [shutil.which("node") or "node", "-e", script], capture_output=True, text=True, check=True
    ).stdout
    assert json.loads(out) == [case["key"] for case in CASES]


def test_saving_a_food_stores_its_name_keys(household: Any) -> None:
    food = saved_household_food(household, "Crème Fraîche")
    assert (food.name_key, food.name_fr_key) == ("creme fraiche", "")


def test_two_names_that_differ_only_by_accent_cannot_both_exist(household: Any) -> None:
    saved_household_food(household, "Creme")
    with pytest.raises(IntegrityError), transaction.atomic():
        saved_household_food(household, "Crème")


def test_adding_an_own_food_refuses_an_accent_twin(ana: Any, household: Any) -> None:
    saved_household_food(household, "Creme")
    with pytest.raises(DuplicateNameError):
        services.create_food(
            actor=ana,
            household=household,
            name="CRÈME",
            measure_type="weight",
        )


def test_lookup_finds_a_catalog_food_by_either_language_without_accents(flour: Any) -> None:
    flour.name_fr = "Farine de blé"
    flour.save()
    assert lookup.food_named(None, "farine de ble") == flour
    assert lookup.food_named(None, "WHEAT FLOUR") == flour


def test_lookup_prefers_the_catalog_over_a_household_twin(household: Any, flour: Any) -> None:
    saved_household_food(household, "Wheat flour 2")
    assert lookup.food_named(household, "wheat flour") == flour


def test_lookup_finds_a_household_food_and_ignores_other_households(
    household: Any, other_household: Any
) -> None:
    mine = saved_household_food(household, "Zaatar")
    saved_household_food(other_household, "Sumac")
    assert lookup.food_named(household, "za'atar") is None
    assert lookup.food_named(household, "ZAATAR") == mine
    assert lookup.food_named(household, "sumac") is None


def test_lookup_of_a_blank_name_is_none(household: Any) -> None:
    assert lookup.food_named(household, "   ") is None


def test_foods_made_in_bulk_get_their_keys(db: Any) -> None:
    food = Food(
        key="x",
        name_en="Œuf",
        name_fr="Œuf",
        measure_type="count",
        unit="pc",
        default_location="fridge",
    )
    food.refresh_name_keys()
    assert food.name_key == "œuf"
