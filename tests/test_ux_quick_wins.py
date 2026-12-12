"""Markup of the first UX round: one main action per card, a commit bar, a linked error summary."""

import re
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from recipes.models import Recipe
from recipes.services import IngredientInput
from tests.factories import add_stock, make_plan, make_recipe
from tests.helpers import app_urls, recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

inventory_url = app_urls("inventory")
groceries_url = app_urls("groceries")
recipes_url = app_urls("recipes")
plans_url = app_urls("plans")


def test_a_stock_card_shows_use_and_keeps_the_rest_under_more(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    add_stock(ana, household, flour)
    client.force_login(ana)
    page = client.get(inventory_url("stock", household)).content.decode()
    card = page[page.index('class="stock-tr') :]
    outside, _, inside = card.partition('<details class="more-actions row-menu">')
    assert ">Use<" in outside or "Use<span" in outside
    for name in ("Move", "Edit", "Throw away"):
        assert name not in outside.split("</div>")[0]  # the visible action row
        assert f">{name}</a>" in inside


def test_the_grocery_list_has_a_commit_bar_with_a_count_and_untick_all(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    make_plan(
        household,
        make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", Decimal(300)),)),
    )
    client.force_login(ana)
    page = client.get(groceries_url("list", household)).content.decode()
    assert 'class="commit-bar"' in page and "data-tick-count" in page
    assert 'role="status"' in page.split('class="commit-count"')[1][:80]
    assert "data-untick-all" in page and "data-tick-all" in page


def test_a_catalog_recipe_leads_with_plan_this_and_copy_is_secondary(
    client: Client, ana: Any, household: Any
) -> None:
    catalog = Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    client.force_login(ana)
    page = client.get(recipes_url("detail", household, recipe_id=catalog.pk)).content.decode()
    assert re.search(r'<a class="button" href="[^"]*kind=cook[^"]*">Plan this</a>', page)
    assert re.search(r'<button type="submit" class="secondary">Copy to my recipes</button>', page)


def test_history_is_grouped_by_day_with_the_kind_as_a_badge(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    add_stock(ana, household, flour)
    client.force_login(ana)
    page = client.get(inventory_url("history", household)).content.decode()
    assert 'class="day-heading"' in page
    assert re.search(r'<span class="badge">Added</span>', page)


def test_a_failing_form_gets_a_focusable_summary_that_links_to_the_field(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.post(
        plans_url("add", household) + "?kind=cook", {"kind": "cook"}
    ).content.decode()
    assert "Please fix the errors below" in page
    assert 'id="form-errors"' in page and 'tabindex="-1"' in page
    assert re.search(r'<li><a href="#id_[^"]+">', page)


def test_the_tools_page_has_one_toggle_per_tool(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    page = client.get(inventory_url("tools", household)).content.decode()
    assert 'aria-pressed="false"' in page and "I do not have this" not in page  # state: aria only


def test_back_links_keep_the_list_the_user_came_from(
    client: Client, ana: Any, household: Any
) -> None:
    catalog = Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    client.force_login(ana)
    came_from = recipes_url("list", household) + "?scope=catalog&q=pan"
    page = client.get(
        recipes_url("detail", household, recipe_id=catalog.pk), {"back": came_from}
    ).content.decode()
    assert (
        f'<a href="{came_from.replace("&", "&amp;")}"><span aria-hidden="true">‹</span> Recipes'
        in page
    )
    assert "back=" in page  # the servings stepper keeps it too


def test_a_back_address_must_stay_inside_the_household(
    client: Client, ana: Any, household: Any, other_household: Any
) -> None:
    client.force_login(ana)
    catalog = Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    for bad in (
        "https://evil.example/",
        "//evil.example/",
        f"/h/{other_household.pk}/recipes/",
        "/h/x/\\evil",
    ):
        page = client.get(
            recipes_url("detail", household, recipe_id=catalog.pk), {"back": bad}
        ).content.decode()
        assert 'href="https://evil' not in page and 'href="//evil' not in page
        assert (
            f'href="/h/{other_household.pk}' not in page and "back=" not in page.split("<main")[1]
        )


def test_stock_actions_return_to_the_filtered_list(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    item = add_stock(ana, household, flour)
    client.force_login(ana)
    back = inventory_url("stock", household) + "?where=pantry"
    edit = inventory_url("edit", household, item_id=item.pk)
    page = client.get(edit, {"back": back}).content.decode()
    assert f'href="{back}"' in page  # Cancel and the back link
    done = client.post(f"{edit}?back={back}", {"amount": "400", "location": "pantry"})
    assert done.status_code == 302 and done["Location"] == back


def test_the_offline_note_is_what_describes_the_save_button(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    make_plan(
        household,
        make_recipe(ana, household, "Bread", (IngredientInput("Wheat flour", Decimal(300)),)),
    )
    client.force_login(ana)
    page = client.get(groceries_url("list", household)).content.decode()
    note = re.search(r'<p[^>]*id="offline-note"[^>]*>', page)
    assert note is not None and 'role="status"' in note.group(0) and "data-text=" in note.group(0)
    assert "aria-describedby" not in page.split("data-commit")[1].split(">")[0]  # only offline
