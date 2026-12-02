"""Adding stock by food id or by food name: one rule set for online and offline."""

from typing import Any

import pytest
from django.test import Client

from inventory.models import StockItem
from tests.helpers import app_urls

pytestmark = pytest.mark.integration
url = app_urls("inventory")


@pytest.fixture
def signed_in(client: Client, ana: Any) -> Client:
    client.force_login(ana)
    return client


def post(client: Client, household: Any, **fields: Any) -> Any:
    return client.post(url("add", household), {"location": "pantry", **fields})


def test_a_known_food_is_added_by_id(signed_in: Client, household: Any, flour: Any) -> None:
    response = post(signed_in, household, food=flour.pk, amount="500")
    assert response.status_code == 302
    (line,) = StockItem.objects.filter(household=household)
    assert line.food == flour and str(line.amount) == "500.000"


def test_a_catalog_name_in_either_language_uses_the_catalog_food(
    signed_in: Client, household: Any, flour: Any
) -> None:
    post(signed_in, household, food_name="farine de ble", amount="200")
    post(signed_in, household, food_name="  WHEAT FLOUR ", amount="100")
    assert {line.food_id for line in StockItem.objects.all()} == {flour.pk}
    assert StockItem.objects.count() == 2


def test_a_new_name_creates_the_households_own_food(signed_in: Client, household: Any) -> None:
    post(signed_in, household, food_name="Grandma jam", measure_type="weight", amount="300")
    (line,) = StockItem.objects.all()
    assert line.food.household == household and line.food.name_en == "Grandma jam"
    assert line.food.unit == "g"


def test_an_own_food_is_reused_by_name_not_duplicated(signed_in: Client, household: Any) -> None:
    for _ in range(2):
        post(signed_in, household, food_name="grandma JAM", measure_type="weight", amount="100")
    assert StockItem.objects.count() == 2
    assert {line.food_id for line in StockItem.objects.all()} and (
        len({line.food_id for line in StockItem.objects.all()}) == 1
    )


def test_a_new_name_needs_a_measure(signed_in: Client, household: Any) -> None:
    response = post(signed_in, household, food_name="Mystery", amount="1")
    assert response.status_code == 200
    assert StockItem.objects.count() == 0


def test_an_unknown_id_or_another_households_food_is_refused(
    signed_in: Client, household: Any, other_household: Any, marc: Any
) -> None:
    from catalog.measures import MeasureType
    from inventory import services

    theirs = services.create_food(
        actor=marc, household=other_household, name="Theirs", measure_type=MeasureType.WEIGHT
    )
    assert post(signed_in, household, food=theirs.pk, amount="1").status_code == 404
    assert post(signed_in, household, food=999999, amount="1").status_code == 404
    assert StockItem.objects.count() == 0


def test_a_bad_amount_changes_nothing_and_creates_no_food(
    signed_in: Client, household: Any
) -> None:
    from catalog.models import Food

    response = post(signed_in, household, food_name="Jam", measure_type="weight", amount="-3")
    assert response.status_code == 200
    assert not Food.objects.filter(household=household).exists()


def test_a_level_food_by_name_takes_a_level(signed_in: Client, household: Any) -> None:
    post(signed_in, household, food_name="Mustard", measure_type="level", level="full")
    (line,) = StockItem.objects.all()
    assert line.food.measure_type == "level" and line.level == "full"


def test_the_picker_page_carries_the_offline_fields(signed_in: Client, household: Any) -> None:
    page = signed_in.get(url("add", household)).content.decode()
    assert "data-offline-queue" in page and 'name="kh_queue"' in page
    assert url("foods_json", household) in page


def test_a_name_that_means_a_food_measured_another_way_is_refused(
    signed_in: Client, household: Any, milk: Any
) -> None:
    response = post(signed_in, household, food_name="Milk", measure_type="weight", amount="200")
    assert response.status_code == 200
    assert StockItem.objects.count() == 0


def test_a_strange_digit_in_the_food_id_is_a_404_not_a_500(
    signed_in: Client, household: Any
) -> None:
    assert post(signed_in, household, food="²", amount="1").status_code == 404
