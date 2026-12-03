"""Every page has the same shape: a back link first, one row of actions, tabs before the content."""

import re
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from inventory.models import StockItem
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput
from tests.helpers import household_url as hh
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def crumb(page: str) -> tuple[str, str] | None:
    match = re.search(
        r'<p class="crumb"><a href="([^"]+)"><span aria-hidden="true">‹</span> ([^<]+)</a></p>',
        page,
    )
    return (match.group(1), match.group(2).strip()) if match else None


@pytest.fixture
def recipe(ana: Any, household: Any, flour: Any) -> Any:
    data = RecipeInput(
        "My cake", 4, None, None, None, (IngredientInput("Wheat flour", Decimal(5)),), (), ()
    )
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


@pytest.fixture
def stock_line(household: Any, flour: Any) -> StockItem:
    return StockItem.objects.create(
        household=household,
        food=flour,
        amount=Decimal(500),
        location="pantry",
    )


def test_the_back_link_is_the_first_thing_on_every_sub_page_and_names_its_parent(
    client: Client, ana: Any, household: Any, recipe: Any, stock_line: StockItem, flour: Any
) -> None:
    from plans.models import Kind, PlanEntry

    entry = PlanEntry.objects.create(
        household=household, kind=Kind.COOK, recipe=recipe, title="My cake", servings=2
    )
    pages = {
        hh("recipes:detail", household, recipe_id=recipe.pk): (
            hh("recipes:list", household),
            "Recipes",
        ),
        hh("recipes:create", household): (hh("recipes:list", household), "Recipes"),
        hh("recipes:edit", household, recipe_id=recipe.pk): (
            hh("recipes:detail", household, recipe_id=recipe.pk),
            "My cake",
        ),
        hh("recipes:delete", household, recipe_id=recipe.pk): (
            hh("recipes:detail", household, recipe_id=recipe.pk),
            "My cake",
        ),
        hh("plans:add", household): (hh("plans:plan", household), "Plan"),
        hh("plans:add", household) + "?kind=cook": (hh("plans:plan", household), "Plan"),
        hh("plans:edit", household, entry_id=entry.pk): (hh("plans:plan", household), "Plan"),
        hh("plans:delete", household, entry_id=entry.pk): (hh("plans:plan", household), "Plan"),
        hh("inventory:tools", household): (hh("households:more", household), "More"),
        hh("households:detail", household): (hh("households:more", household), "More"),
        hh("inventory:history", household): (hh("inventory:stock", household), "Stock"),
        hh("inventory:add", household): (hh("inventory:stock", household), "Stock"),
        hh("inventory:add_food", household, food_id=flour.pk): (
            hh("inventory:add", household),
            "Add to stock",
        ),
        hh("inventory:food_new", household): (hh("inventory:add", household), "Add to stock"),
        hh("inventory:add_dish", household): (hh("inventory:add", household), "Add to stock"),
        hh("inventory:edit", household, item_id=stock_line.pk): (
            hh("inventory:stock", household),
            "Stock",
        ),
        hh("inventory:used", household, item_id=stock_line.pk): (
            hh("inventory:stock", household),
            "Stock",
        ),
        hh("inventory:move", household, item_id=stock_line.pk): (
            hh("inventory:stock", household),
            "Stock",
        ),
        hh("inventory:discard", household, item_id=stock_line.pk): (
            hh("inventory:stock", household),
            "Stock",
        ),
    }
    client.force_login(ana)
    for url, expected in pages.items():
        page = client.get(url).content.decode()
        assert crumb(page) == expected, url
        assert page.index('class="crumb"') < page.index("<h1"), url


def test_tab_pages_have_no_back_link(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    for name in (
        "inventory:stock",
        "recipes:list",
        "plans:plan",
        "groceries:list",
        "households:more",
    ):
        assert 'class="crumb"' not in client.get(hh(name, household)).content.decode(), name


def test_the_old_bottom_back_buttons_and_the_second_action_row_name_are_gone(
    client: Client, ana: Any, household: Any, recipe: Any
) -> None:
    client.force_login(ana)
    for url in (
        hh("recipes:detail", household, recipe_id=recipe.pk),
        hh("inventory:history", household),
        hh("inventory:stock", household),
        hh("inventory:add", household),
    ):
        page = client.get(url).content.decode()
        assert (
            "page-actions" not in page and "All recipes" not in page and "Back to stock" not in page
        )


def test_the_recipe_page_has_one_filled_button_then_sections_and_a_last_text_only_delete(
    client: Client, ana: Any, household: Any, recipe: Any
) -> None:
    client.force_login(ana)
    page = client.get(hh("recipes:detail", household, recipe_id=recipe.pk)).content.decode()
    assert page.count('class="button"') == 1
    assert page.index("Edit recipe") < page.index('class="section"') < page.index("Delete recipe")
    assert page.count('class="section"') >= 2
    assert re.search(r'class="button quiet danger-text"[^>]*>Delete recipe', page)


def test_a_catalog_recipe_offers_copy_as_its_one_filled_button(
    client: Client, ana: Any, household: Any
) -> None:
    from recipes.models import Recipe

    catalog = Recipe.objects.create(
        **recipe_output(), key="p", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    client.force_login(ana)
    page = client.get(hh("recipes:detail", household, recipe_id=catalog.pk)).content.decode()
    assert page.index("Copy to my recipes") < page.index('class="section"')
    assert "Edit recipe" not in page and "Delete recipe" not in page


def test_the_servings_control_is_one_pill_with_a_minus_and_a_plus(
    client: Client, ana: Any, household: Any, recipe: Any
) -> None:
    client.force_login(ana)
    page = client.get(hh("recipes:detail", household, recipe_id=recipe.pk)).content.decode()
    pill = re.search(r'<div class="stepper".*?</div>', page, re.S)
    assert pill is not None
    assert (
        "Fewer servings" in pill.group(0)
        and "More servings" in pill.group(0)
        and "4 servings" in pill.group(0)
    )


def test_the_section_tabs_come_before_the_page_content_and_name_the_household(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(hh("recipes:list", household)).content.decode()
    assert page.index('class="tabs"') < page.index('<main id="main"')
    assert (
        'class="tabs-title"' in page and household.name in page.split('class="tabs-title"')[1][:80]
    )


def test_lists_are_grids_so_wide_screens_can_use_the_room(
    client: Client, ana: Any, household: Any, recipe: Any, stock_line: StockItem
) -> None:
    client.force_login(ana)
    assert 'class="card-grid"' in client.get(hh("recipes:list", household)).content.decode()
    assert 'class="card-grid"' in client.get(hh("inventory:stock", household)).content.decode()


def test_the_servings_control_is_disabled_at_its_limits(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    one = recipe_services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "Solo", 1, None, None, None, (IngredientInput("Wheat flour", Decimal(5)),), (), ()
        ),
    )
    client.force_login(ana)
    page = client.get(hh("recipes:detail", household, recipe_id=one.pk)).content.decode()
    assert re.search(
        r'<span class="step-button" role="link" aria-disabled="true"[^>]*>−</span>', page
    )
    assert re.search(r'<a class="step-button" href="[^"]*servings=2"', page)


def test_copy_says_it_copies_the_recipe_as_written_when_servings_were_changed(
    client: Client, ana: Any, household: Any
) -> None:
    from recipes.models import Recipe

    catalog = Recipe.objects.create(
        **recipe_output(), key="p", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    client.force_login(ana)
    url = hh("recipes:detail", household, recipe_id=catalog.pk)
    assert "copied as written" not in client.get(url).content.decode()
    assert "copied as written" in client.get(url + "?servings=8").content.decode()
