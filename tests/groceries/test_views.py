"""Tests for the grocery list page."""

import re
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from catalog.measures import Level
from inventory import services as inventory_services
from plans.models import Kind
from recipes.services import IngredientInput, ToolInput
from tests.groceries.helpers import plan, recipe
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
url = app_urls("groceries")


def test_the_list_needs_a_sign_in_and_membership(client: Client, marc: Any, household: Any) -> None:
    assert client.get(url("list", household)).status_code == 302
    client.force_login(marc)
    assert client.get(url("list", household)).status_code == 404


def test_an_empty_list_says_so_and_offers_the_plan(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    assert "Nothing to buy" in page and "Go to the plan" in page
    assert "I went shopping" not in page
    assert re.search(r'aria-current="page">Groceries</a>', page)


def test_the_list_shows_each_section_with_amounts_and_who_needs_what(
    client: Client, ana: Any, household: Any, flour: Any, salt: Any, pan: Any
) -> None:
    lines = (IngredientInput("Wheat flour", D(300)),)
    plan(household, recipe(ana, household, "Bread", lines, (ToolInput("Pan", True),)))
    inventory_services.add_stock(
        actor=ana,
        household=household,
        ingredient=salt,
        amount=None,
        level=Level.OUT,
        location="pantry",
        expiry_date=None,
    )
    plan(household, None, kind=Kind.BOUGHT, title="Pizza", servings=2)
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    for heading in ("To buy", "Running out", "Ready meals", "Tools"):
        assert f"<h2>{heading}</h2>" in page
    assert "Wheat flour" in page and "300 g needed" in page and "for Bread" in page
    assert "Salt" in page and "Pizza" in page and "portions" in page and "Pan" in page
    assert page.count("<button") >= 1 and "Add ticked items to stock" in page


def test_a_covered_plan_leaves_nothing_to_buy(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    from tests.groceries.helpers import stock

    stock(ana, household, flour, "500")
    plan(household, recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),)))
    client.force_login(ana)
    assert "Nothing to buy" in client.get(url("list", household)).content.decode()


def test_the_page_uses_a_fixed_number_of_queries(
    client: Client, ana: Any, household: Any, flour: Any, django_assert_max_num_queries: Any
) -> None:
    r = recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),))
    for _ in range(12):
        plan(household, r)
    client.force_login(ana)
    client.get(url("list", household))
    with django_assert_max_num_queries(22):
        client.get(url("list", household))
