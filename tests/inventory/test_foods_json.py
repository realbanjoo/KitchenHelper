"""The saved food list endpoint a phone fetches for offline use."""

from typing import Any

import pytest
from django.test import Client

from catalog.measures import MeasureType
from catalog.models import Food
from inventory import services
from tests.helpers import app_urls

pytestmark = pytest.mark.integration
url = app_urls("inventory")


def test_a_member_gets_the_list_with_an_etag(client: Client, ana: Any, household: Any) -> None:
    Food.objects.create(
        key="flour",
        name_en="Flour",
        name_fr="Farine",
        measure_type="weight",
        unit="g",
        default_location="pantry",
        essential=True,
    )
    client.force_login(ana)
    response = client.get(url("foods_json", household))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert "private" in response["Cache-Control"]
    assert response["ETag"]
    assert [entry["name_en"] for entry in response.json()["foods"]] == ["Flour"]


def test_the_same_etag_gets_a_304(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    first = client.get(url("foods_json", household))
    again = client.get(url("foods_json", household), HTTP_IF_NONE_MATCH=first["ETag"])
    assert again.status_code == 304


def test_the_etag_changes_when_the_household_adds_a_food(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    first = client.get(url("foods_json", household))
    services.create_food(
        actor=ana, household=household, name="Jam", measure_type=MeasureType.WEIGHT
    )
    second = client.get(url("foods_json", household))
    assert second["ETag"] != first["ETag"]


def test_a_non_member_and_a_visitor_get_nothing(client: Client, marc: Any, household: Any) -> None:
    assert client.get(url("foods_json", household)).status_code == 302
    client.force_login(marc)
    assert client.get(url("foods_json", household)).status_code == 404


def test_it_never_lists_another_households_foods(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    services.create_food(
        actor=marc, household=other_household, name="Secret", measure_type=MeasureType.WEIGHT
    )
    client.force_login(ana)
    body = client.get(url("foods_json", household)).content.decode()
    assert "Secret" not in body
