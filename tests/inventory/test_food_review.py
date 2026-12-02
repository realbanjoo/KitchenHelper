"""The "Did you mean ...?" page where members match their own foods with the catalog."""

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from catalog.models import Food
from inventory.models import StockItem
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]
url = app_urls("inventory")


def catalog_cheese() -> Food:
    return Food.objects.create(
        key="cheese",
        name_en="Cheese",
        name_fr="Fromage",
        measure_type="weight",
        unit="g",
        default_location="fridge",
    )


def own(household: Any, name: str = "Cheese", **fields: Any) -> Food:
    values = {"measure_type": "weight", "unit": "g", "default_location": "fridge", **fields}
    return Food.objects.create(household=household, name_en=name, **values)


def stock_page(client: Client, household: Any) -> str:
    return client.get(url("stock", household)).content.decode()


@pytest.fixture
def signed_in(client: Client, ana: Any) -> Client:
    client.force_login(ana)
    return client


def test_the_page_lists_own_foods_with_candidates(signed_in: Client, household: Any) -> None:
    catalog_cheese()
    own(household)
    page = signed_in.get(url("food_review", household)).content.decode()
    assert "Did you mean" in page and "Accept all exact matches" in page


def test_the_stock_page_offers_the_review_only_when_there_is_something(
    signed_in: Client, household: Any
) -> None:
    assert (
        url("food_review", household) not in signed_in.get(url("stock", household)).content.decode()
    )
    catalog_cheese()
    own(household)
    page = signed_in.get(url("stock", household)).content.decode()
    assert url("food_review", household) in page


def test_accepting_merges_and_keeps_the_amounts(signed_in: Client, household: Any) -> None:
    target = catalog_cheese()
    mine = own(household)
    StockItem.objects.create(
        household=household, food=mine, amount=Decimal("200"), location="fridge"
    )
    response = signed_in.post(
        url("food_review", household), {"action": "accept", "food": mine.pk, "target": target.pk}
    )
    assert response.status_code == 302
    assert StockItem.objects.get().food == target
    assert not Food.objects.filter(pk=mine.pk).exists()


def test_a_different_unit_without_a_factor_changes_nothing(
    signed_in: Client, household: Any
) -> None:
    target = catalog_cheese()
    mine = own(household, measure_type="count", unit="item")
    response = signed_in.post(
        url("food_review", household), {"action": "accept", "food": mine.pk, "target": target.pk}
    )
    assert response.status_code == 302
    assert Food.objects.filter(pk=mine.pk).exists()


def test_accept_all_exact_merges_only_same_name_and_unit(signed_in: Client, household: Any) -> None:
    catalog_cheese()
    exact = own(household)
    other = own(household, "Cheese slices", measure_type="count", unit="item")
    signed_in.post(url("food_review", household), {"action": "accept_exact"})
    assert not Food.objects.filter(pk=exact.pk).exists()
    assert Food.objects.filter(pk=other.pk).exists()


def test_keeping_mine_is_remembered(signed_in: Client, household: Any) -> None:
    catalog_cheese()
    mine = own(household)
    signed_in.post(url("food_review", household), {"action": "dismiss", "food": mine.pk})
    mine.refresh_from_db()
    assert mine.match_dismissed
    assert (
        url("food_review", household) not in signed_in.get(url("stock", household)).content.decode()
    )


def test_another_households_food_is_a_404(
    signed_in: Client, household: Any, other_household: Any
) -> None:
    target = catalog_cheese()
    theirs = own(other_household)
    response = signed_in.post(
        url("food_review", household), {"action": "accept", "food": theirs.pk, "target": target.pk}
    )
    assert response.status_code == 404
    assert Food.objects.filter(pk=theirs.pk).exists()


def test_a_non_member_gets_a_404(client: Client, marc: Any, household: Any) -> None:
    client.force_login(marc)
    assert client.get(url("food_review", household)).status_code == 404
