"""Food icons: one per catalog key, aisle fallback, a basket for unknown free text."""

from pathlib import Path

import pytest
from django.template import Context, Template

from catalog.icons import AISLE_ICON, BASKET, ICON_BY_KEY, icon_for_food, icon_for_name, icon_slug
from catalog.models import Aisle, Food
from households.models import Household

FOODS_DIR = Path(__file__).resolve().parents[2] / "core" / "static" / "core" / "foods"


def test_every_icon_file_exists_and_every_icon_in_the_folder_is_used() -> None:
    used = {*ICON_BY_KEY.values(), *AISLE_ICON.values(), BASKET}
    on_disk = {path.stem for path in FOODS_DIR.glob("*.webp")}
    assert used <= on_disk
    assert on_disk <= used


def test_every_aisle_has_an_icon() -> None:
    assert {aisle.value for aisle in Aisle} <= set(AISLE_ICON)


def test_a_mapped_key_gets_its_own_icon_in_any_language() -> None:
    assert icon_slug("tomato", "produce") == "tomato"
    food = Food(key="tomato", name_en="Tomato", name_fr="Tomate", aisle="produce")
    assert icon_for_food(food) == "tomato"


def test_an_unmapped_or_household_food_falls_back_to_its_aisle() -> None:
    assert icon_slug("sugar", "pantry") == AISLE_ICON["pantry"]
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
