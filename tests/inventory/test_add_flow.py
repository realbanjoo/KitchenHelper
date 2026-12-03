"""Adding stock quickly: recent foods on an empty search and "add and add another"."""

from typing import Any

import pytest
from django.test import Client

from inventory import queries
from inventory.models import StockItem
from tests.factories import add_stock
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

url = app_urls("inventory")


def test_recent_foods_are_the_ones_added_last_each_once(
    ana: Any, household: Any, flour: Any, milk: Any, salt: Any
) -> None:
    add_stock(ana, household, flour)
    add_stock(ana, household, milk, amount="1000")
    add_stock(ana, household, flour)  # again: it is still listed once, and now the newest
    assert [food.pk for food in queries.recent_foods(household)] == [flour.pk, milk.pk]
    assert queries.recent_foods(household, limit=1) == [flour]


def test_other_households_recent_foods_are_not_shown(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    add_stock(marc, other_household, flour)
    assert queries.recent_foods(household) == []


def test_an_empty_search_offers_recent_foods_and_a_query_does_not(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    add_stock(ana, household, flour)
    client.force_login(ana)
    empty = client.get(url("add", household)).content.decode()
    assert "Recently added" in empty and url("add_food", household, food_id=flour.pk) in empty
    searched = client.get(url("add", household), {"q": "zzz"}).content.decode()
    assert "Recently added" not in searched


def test_add_and_add_another_returns_to_the_search(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    target = url("add_food", household, food_id=flour.pk)
    assert 'name="another"' in client.get(target).content.decode()
    data = {"amount": "500", "location": "pantry", "another": "1"}
    done = client.post(target, data)
    assert done.status_code == 302 and done["Location"] == url("add", household)
    plain = client.post(target, {"amount": "200", "location": "pantry"})
    assert plain["Location"] == url("stock", household)
    assert StockItem.objects.filter(household=household).count() == 2
