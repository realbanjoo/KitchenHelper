"""The Use soon card on the Plan and Stock pages."""

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from catalog.measures import Level
from inventory import services as inventory_services
from recipes.services import IngredientInput
from tests.groceries.helpers import plan, recipe, stock
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)
plans = app_urls("plans")
inventory = app_urls("inventory")


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


@pytest.fixture
def expiring(ana: Any, household: Any, milk: Any, onion: Any) -> dict[str, Any]:
    stock(ana, household, milk, "800", expiry_date=TODAY + timedelta(days=2))
    stock(ana, household, onion, "3", expiry_date=TODAY + timedelta(days=20))
    custard = recipe(ana, household, "Custard", (IngredientInput("Milk", D(200)),))
    return {"recipe": custard, "milk": milk, "onion": onion}


def test_the_plan_page_shows_the_card_with_ideas_and_a_prefilled_link(
    client: Client, ana: Any, household: Any, expiring: dict[str, Any]
) -> None:
    client.force_login(ana)
    page = client.get(plans("plan", household)).content.decode()
    assert '<h2 id="use-soon-title">Use soon</h2>' in page
    assert "Milk 800 ml" in page and "expires in 2 days" in page
    assert "nothing in your plan uses it" in page and "Custard" in page
    link = re.search(r'href="([^"]*kind=cook[^"]*)"', page)
    assert link is not None and f"recipe={expiring['recipe'].pk}" in link.group(1)
    followed = client.get(link.group(1).replace("&amp;", "&")).content.decode()
    assert 'value="Custard"' in followed


def test_there_is_no_card_when_nothing_expires(
    client: Client, ana: Any, household: Any, milk: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=TODAY + timedelta(days=30))
    client.force_login(ana)
    assert "Use soon" not in client.get(plans("plan", household)).content.decode()
    assert "Use soon" not in client.get(inventory("stock", household)).content.decode()


def test_the_stock_page_shows_the_same_card_and_a_cook_with_this_link_on_soon_lines_only(
    client: Client, ana: Any, household: Any, expiring: dict[str, Any]
) -> None:
    client.force_login(ana)
    page = client.get(inventory("stock", household)).content.decode()
    assert "Use soon" in page and "Custard" in page
    # milk only (the onion expires in 20 days): on its line, and again in the detail pane that
    # shows the first line on a wide screen
    assert page.count("Cook with this") == 2
    assert f"?use=f:{expiring['milk'].pk}#use-soon" in page


def test_use_limits_the_card_to_one_ingredient_and_a_forged_value_is_ignored(
    client: Client, ana: Any, household: Any, expiring: dict[str, Any]
) -> None:
    stock(ana, household, expiring["onion"], "2", expiry_date=TODAY + timedelta(days=1))
    recipe(ana, household, "Onion soup", (IngredientInput("Onion", D(1)),))
    client.force_login(ana)
    base = inventory("stock", household)
    only = client.get(f"{base}?use=f:{expiring['milk'].pk}").content.decode()
    assert "Ideas for Milk" in only and "Show all" in only
    assert "Custard" in only and "Onion soup" not in only
    forged = client.get(f"{base}?use=%3Cscript%3E").content.decode()
    assert "Use soon" in forged and "<script>" not in forged and "Ideas for" not in forged


def test_use_and_the_place_filter_combine(
    client: Client, ana: Any, household: Any, expiring: dict[str, Any]
) -> None:
    client.force_login(ana)
    page = client.get(inventory("stock", household) + "?where=pantry&use=f:1").content.decode()
    assert page  # no error whatever the combination


def test_an_expiring_dish_is_listed_and_levels_at_out_have_no_link(
    client: Client, ana: Any, household: Any, salt: Any
) -> None:
    inventory_services.add_dish(
        actor=ana, household=household, name="Lasagne", portions=D(2), location="fridge",
        expiry_date=TODAY + timedelta(days=1),
    )  # fmt: skip
    inventory_services.add_stock(
        actor=ana, household=household, food=salt, amount=None, level=Level.OUT,
        location="pantry", expiry_date=TODAY + timedelta(days=1),
    )  # fmt: skip
    client.force_login(ana)
    page = client.get(inventory("stock", household)).content.decode()
    assert "Eat soon" in page and "Lasagne" in page and "Plan to eat it" not in page
    assert "Cook with this" not in page


def test_only_members_see_anything(
    client: Client, marc: Any, household: Any, expiring: dict[str, Any]
) -> None:
    client.force_login(marc)
    assert client.get(plans("plan", household)).status_code == 404
    assert client.get(inventory("stock", household)).status_code == 404


def test_the_pages_use_a_bounded_number_of_queries(
    client: Client,
    ana: Any,
    household: Any,
    expiring: dict[str, Any],
    django_assert_max_num_queries: Any,
) -> None:
    for number in range(15):
        recipe(ana, household, f"Dish {number}", (IngredientInput("Milk", D(10)),))
    client.force_login(ana)
    client.get(plans("plan", household))
    with django_assert_max_num_queries(30):
        client.get(plans("plan", household))
    with django_assert_max_num_queries(30):
        client.get(inventory("stock", household))


def test_the_links_only_appear_for_what_the_card_shows_and_keep_the_place_filter(
    client: Client, ana: Any, household: Any, milk: Any
) -> None:
    stock(ana, household, milk, "800", expiry_date=TODAY + timedelta(days=1))
    pancakes = recipe(ana, household, "Pancakes", (IngredientInput("Milk", D(800)),))
    planned = plan(household, pancakes)
    client.force_login(ana)
    page = client.get(inventory("stock", household)).content.decode()
    assert "Cook with this" not in page  # the plan uses all of it: nothing to suggest
    planned.delete()
    filtered = client.get(inventory("stock", household) + "?where=cellar").content.decode()
    assert "Cook with this" not in filtered  # the milk is in the pantry, not the cellar
    fridge = client.get(inventory("stock", household) + "?where=pantry").content.decode()
    assert f"?where=pantry&amp;use=f:{milk.pk}#use-soon" in fridge
