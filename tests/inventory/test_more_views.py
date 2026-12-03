"""Tests for custom foods (ready meals included) and the history page."""

import uuid
from typing import Any

import pytest
from django.test import Client
from django.urls import NoReverseMatch, reverse

from catalog.measures import MeasureType
from catalog.models import Food
from inventory import services
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


url = app_urls("inventory")


# --- Foods of the household's own ---------------------------------------------------------


def test_the_search_page_has_one_way_to_add_something_that_is_not_in_the_list(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("add", household) + "?q=zzz").content.decode()
    assert "Add food that is not in the list" in page and url("food_new", household) in page
    assert "Add a dish" not in page and page.count(url("food_new", household)) == 1


def test_a_food_is_created_and_leads_straight_to_the_add_form(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    response = client.post(
        url("food_new", household),
        {
            "name": "Zaatar",
            "measure_type": "weight",
            "default_location": "pantry",
            "shelf_life_days": "365",
        },
    )
    custom = Food.objects.get(household=household)
    assert (custom.unit, custom.default_shelf_life_days) == ("g", 365)
    assert response["Location"] == url("add_food", household, food_id=custom.pk)
    form = client.get(response["Location"]).content.decode()
    assert "Add Zaatar" in form


def test_a_duplicate_food_name_shows_an_error_and_creates_nothing_new(
    client: Client, ana: Any, household: Any
) -> None:
    services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    client.force_login(ana)
    page = client.post(
        url("food_new", household),
        {"name": "zaatar", "measure_type": "count", "default_location": "pantry"},
    ).content.decode()
    assert "already have something" in page
    assert Food.objects.filter(household=household).count() == 1


def test_foods_of_a_household_are_private_to_it(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    services.create_food(
        actor=marc, household=other_household, name="Secret sauce", measure_type=MeasureType.VOLUME
    )
    client.force_login(ana)
    assert "Secret sauce" not in client.get(url("add", household) + "?q=secret").content.decode()
    assert client.get(url("food_new", other_household)).status_code == 404


# --- Dishes ----------------------------------------------------------------------------------


def test_there_is_no_separate_screen_for_adding_a_dish() -> None:
    with pytest.raises(NoReverseMatch):
        reverse("inventory:add_dish", kwargs={"household_id": uuid.uuid4()})


def test_a_ready_meal_is_added_as_a_food_measured_in_portions(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    response = client.post(
        url("food_new", household),
        {"name": "Pad thai", "measure_type": "portions", "default_location": "fridge"},
    )
    dish = Food.objects.get(household=household)
    assert (dish.name_en, dish.unit, dish.measure_type) == ("Pad thai", "portion", "portions")
    assert response["Location"] == url("add_food", household, food_id=dish.pk)
    added = client.post(response["Location"], {"amount": "2", "location": "fridge"})
    assert added.status_code == 302
    stock = client.get(url("stock", household)).content.decode()
    assert "Pad thai" in stock and "2 portions" in stock


def test_the_food_form_offers_portions_for_ready_meals(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("food_new", household)).content.decode()
    assert 'value="portions"' in page and "ready meals" in page


def test_the_custom_item_page_says_what_its_button_does(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("food_new", household)).content.decode()
    assert "Create and add to stock" in page and ">Continue<" not in page


def test_a_food_takes_the_chosen_aisle_and_defaults_to_other(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("food_new", household)).content.decode()
    assert 'name="aisle"' in page and "Dairy and eggs" in page
    base = {"measure_type": "weight", "default_location": "pantry"}
    client.post(url("food_new", household), {**base, "name": "Feta", "aisle": "dairy_eggs"})
    client.post(url("food_new", household), {**base, "name": "Zaatar"})
    aisles = dict(Food.objects.filter(household=household).values_list("name_en", "aisle"))
    assert aisles == {"Feta": "dairy_eggs", "Zaatar": "other"}


def test_a_forged_aisle_is_refused(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    response = client.post(
        url("food_new", household),
        {"name": "Feta", "measure_type": "weight", "default_location": "pantry", "aisle": "attic"},
    )
    assert response.status_code == 200 and not Food.objects.filter(household=household).exists()
