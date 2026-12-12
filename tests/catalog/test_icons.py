"""Food icons: one per catalog key, aisle fallback, a basket for unknown free text."""

import csv
from pathlib import Path

import pytest
from django.template import Context, Template

from catalog.icons import (
    AISLE_ICON,
    BASKET,
    ICON_SLUGS,
    icon_for_food,
    icon_for_name,
    icon_slug,
)
from catalog.models import Aisle, Food
from households.models import Household

FOODS_DIR = Path(__file__).resolve().parents[2] / "core" / "static" / "core" / "foods"


def test_the_known_icons_are_exactly_the_files_on_disk() -> None:
    assert {path.stem for path in FOODS_DIR.glob("*.webp")} == set(ICON_SLUGS)


def test_every_icon_is_used_by_the_starter_catalog_an_aisle_or_the_basket() -> None:
    catalog = FOODS_DIR.parents[3] / "starter-catalog" / "foods.csv"
    with catalog.open(newline="") as handle:
        chosen = {row["icon"] for row in csv.DictReader(handle) if row["icon"]}
    assert chosen <= set(ICON_SLUGS)
    assert chosen | set(AISLE_ICON.values()) | {BASKET} == set(ICON_SLUGS)


def test_every_aisle_has_an_icon() -> None:
    assert {aisle.value for aisle in Aisle} <= set(AISLE_ICON)


def test_a_food_with_an_icon_shows_it_in_any_language() -> None:
    assert icon_slug("tomato", "produce") == "tomato"
    food = Food(key="tomato", name_en="Tomato", name_fr="Tomate", aisle="produce", icon="tomato")
    assert icon_for_food(food) == "tomato"


def test_an_unmapped_or_household_food_falls_back_to_its_aisle() -> None:
    assert icon_slug("", "pantry") == AISLE_ICON["pantry"]
    assert icon_slug("not-a-picture", "pantry") == AISLE_ICON["pantry"]
    assert icon_slug(None, "dairy_eggs") == AISLE_ICON["dairy_eggs"]
    assert icon_slug(None, "nonsense") == AISLE_ICON["other"]


@pytest.mark.django_db
def test_a_typed_name_matches_a_catalog_food_in_english_or_french() -> None:
    household = Household.objects.create(name="Casa")
    Food.objects.create(
        key="tomato",
        name_en="Tomato",
        name_fr="Tomate",
        measure_type="count",
        unit="item",
        default_location="pantry",
        aisle="produce",
        icon="tomato",
    )
    for name in ("Tomato", "tomate", "TOMATE"):
        assert icon_for_name(household, name) == "tomato"
    assert icon_for_name(household, "unicorn tears") == BASKET


def test_the_tag_renders_a_decorative_image() -> None:
    html = Template("{% load food_icons %}{% food_icon 'tomato' %}{% food_icon %}").render(
        Context()
    )
    assert 'alt=""' in html
    assert "core/foods/tomato.webp" in html
    assert f"core/foods/{BASKET}.webp" in html


@pytest.mark.django_db
def test_the_migration_fills_icons_of_foods_seeded_before_they_existed() -> None:
    import importlib

    migration = importlib.import_module("catalog.migrations.0003_fill_food_icons")
    from django.apps import apps

    Food.objects.create(
        key="tomato",
        name_en="Tomato",
        name_fr="Tomate",
        measure_type="count",
        unit="item",
        default_location="pantry",
        aisle="produce",
    )
    migration.fill_icons(apps, None)
    assert Food.objects.get(key="tomato").icon == "tomato"
