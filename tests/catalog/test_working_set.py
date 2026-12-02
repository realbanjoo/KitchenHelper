"""The saved food list a phone keeps: used foods, own foods and the essentials."""

from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from catalog import queries
from catalog.csv_io import FOOD_COLUMNS, export_foods, parse_foods
from catalog.measures import MeasureType
from catalog.models import Food
from catalog.services import food_rows_from_db
from inventory import services as inventory_services

pytestmark = pytest.mark.integration


def _food(key: str, **fields: Any) -> Food:
    values: dict[str, Any] = {
        "name_en": key.title(),
        "name_fr": f"{key.title()} fr",
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
    }
    values.update(fields)
    return Food.objects.create(key=key, **values)


def test_a_household_food_cannot_be_essential(household: Any) -> None:
    food = Food(household=household, name_en="Mine", measure_type="count", unit="item")
    food.default_location = "pantry"
    food.essential = True
    with pytest.raises(ValidationError):
        food.full_clean()


def test_only_essential_catalog_foods_are_listed_for_a_new_household(household: Any) -> None:
    _food("flour", essential=True)
    _food("saffron")
    names = [entry["name_en"] for entry in queries.working_set(household)]
    assert names == ["Flour"]


def test_used_foods_are_listed_even_when_not_essential(ana: Any, household: Any) -> None:
    saffron = _food("saffron")
    _food("rice")
    inventory_services.add_stock(
        actor=ana,
        household=household,
        food=saffron,
        amount=Decimal("5"),
        level=None,
        location="pantry",
        expiry_date=None,
        accepted_default=True,
    )
    names = [entry["name_en"] for entry in queries.working_set(household)]
    assert names == ["Saffron"]


def test_own_foods_are_listed_and_never_another_households(
    ana: Any, household: Any, other_household: Any, marc: Any
) -> None:
    inventory_services.create_food(
        actor=ana, household=household, name="Grandma jam", measure_type=MeasureType.WEIGHT
    )
    inventory_services.create_food(
        actor=marc, household=other_household, name="Secret sauce", measure_type=MeasureType.WEIGHT
    )
    entries = queries.working_set(household)
    assert [(e["name_en"], e["custom"]) for e in entries] == [("Grandma jam", True)]


def test_entries_carry_what_the_form_needs(household: Any) -> None:
    _food("flour", essential=True, default_shelf_life_days=365, default_pack_size="1000")
    entry = queries.working_set(household)[0]
    assert set(entry) == {
        "id",
        "name_en",
        "name_fr",
        "measure_type",
        "unit",
        "aisle",
        "default_location",
        "default_shelf_life_days",
        "default_pack_size",
        "always_available",
        "custom",
        "essential",
    }
    assert entry["default_pack_size"] == "1000"
    assert entry["unit"] == "g"


def test_the_cap_never_drops_own_foods(ana: Any, household: Any, settings: Any) -> None:
    for number in range(5):
        _food(f"ess{number}", essential=True)
    inventory_services.create_food(
        actor=ana, household=household, name="Mine", measure_type=MeasureType.WEIGHT
    )
    entries = queries.working_set(household, limit=3)
    assert len(entries) == 3
    assert "Mine" in {e["name_en"] for e in entries}


def test_the_order_is_stable_and_the_digest_changes_with_content(household: Any) -> None:
    _food("a", essential=True)
    first = queries.working_set(household)
    assert first == queries.working_set(household)
    digest = queries.working_set_digest(first)
    _food("b", essential=True)
    assert queries.working_set_digest(queries.working_set(household)) != digest


@pytest.mark.django_db
def test_the_essential_flag_round_trips_through_the_catalog_file() -> None:
    food = _food("flour", essential=True)
    rows = food_rows_from_db([food])
    assert export_foods(rows).splitlines()[1].endswith(",true")
    assert rows[0].essential is True
    assert FOOD_COLUMNS[-1] == "essential"


def test_a_file_without_the_essential_column_still_reads() -> None:
    header = ",".join(FOOD_COLUMNS[:-1])
    text = f"{header}\nflour,Flour,Farine,weight,g,pantry,,,false,pantry\n"
    result = parse_foods(text)
    assert result.errors == ()
    assert result.rows[0].essential is False


def test_the_starter_catalog_flags_about_a_hundred_essentials() -> None:
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / "starter-catalog" / "foods.csv").read_text(
        encoding="utf-8"
    )
    flagged = [row for row in parse_foods(text).rows if row.essential]
    assert 60 <= len(flagged) <= 130
