"""Tests for custom ingredients, dishes and the history page."""

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from catalog.measures import MeasureType
from catalog.models import Food
from inventory import removal, services
from inventory.models import EventKind, StockEvent, StockItem
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


url = app_urls("inventory")


# --- Foods of the household's own ----------------------------------------------------------------------


def test_the_search_page_links_to_creating_a_food_and_to_dishes(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("add", household) + "?q=zzz").content.decode()
    assert "Add food that is not in the list" in page and url("food_new", household) in page
    assert "Add a dish" in page and url("add_dish", household) in page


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


def test_a_dish_is_added_with_portions_as_a_household_food(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    response = client.post(
        url("add_dish", household),
        {"name": "Pad thai", "portions": "2", "location": "fridge", "expiry_date": "2027-01-05"},
    )
    assert response["Location"] == url("stock", household)
    dish = StockItem.objects.get()
    assert (dish.display_name, dish.amount) == ("Pad thai", Decimal("2"))
    assert Food.objects.get(household=household).name_en == "Pad thai"
    stock = client.get(response["Location"]).content.decode()
    assert "Pad thai" in stock and "2 portions" in stock


def test_dishes_entered_before_are_offered_and_prefill_the_name(
    client: Client, ana: Any, household: Any
) -> None:
    services.add_dish(
        actor=ana,
        household=household,
        name="Pad thai",
        portions=Decimal(1),
        location="fridge",
        expiry_date=None,
    )
    known = Food.objects.get(household=household)
    client.force_login(ana)
    page = client.get(url("add_dish", household)).content.decode()
    assert "Dishes you entered before" in page and f"?known={known.pk}" in page
    prefilled = client.get(url("add_dish", household) + f"?known={known.pk}").content.decode()
    assert 'value="Pad thai"' in prefilled


def test_dishes_of_another_household_are_never_listed_or_used(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    services.add_dish(
        actor=marc,
        household=other_household,
        name="Secret stew",
        portions=Decimal(1),
        location="fridge",
        expiry_date=None,
    )
    theirs = Food.objects.get(household=other_household)
    client.force_login(ana)
    page = client.get(url("add_dish", household) + f"?known={theirs.pk}").content.decode()
    assert "Secret stew" not in page


def test_a_dish_needs_a_name_and_portions(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    response = client.post(
        url("add_dish", household), {"name": " ", "portions": "0", "location": "fridge"}
    )
    assert response.status_code == 200 and "errorlist" in response.content.decode()
    assert not StockItem.objects.exists()


def test_a_dish_can_be_used_moved_and_discarded_with_portions_wording(
    client: Client, ana: Any, household: Any
) -> None:
    dish = services.add_dish(
        actor=ana,
        household=household,
        name="Lasagna",
        portions=Decimal(4),
        location="fridge",
        expiry_date=None,
    )
    client.force_login(ana)
    assert (
        "Amount used (portions)"
        in client.get(url("used", household, item_id=dish.pk)).content.decode()
    )
    client.post(url("used", household, item_id=dish.pk), {"amount": "1"})
    client.post(
        url("move", household, item_id=dish.pk),
        {"location": "freezer", "expiry_date": "2027-03-01", "portions": "2"},
    )
    assert sorted(StockItem.objects.values_list("location", "amount")) == [
        ("freezer", Decimal("2")),
        ("fridge", Decimal("1")),
    ]


# --- History ---------------------------------------------------------------------------------


def test_the_history_lists_what_happened_newest_first_with_who_and_why(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any
) -> None:
    first = services.add_stock(
        actor=ana,
        household=household,
        food=flour,
        amount=Decimal(500),
        level=None,
        location="pantry",
        expiry_date=None,
    )
    second = services.add_stock(
        actor=ana,
        household=household,
        food=milk,
        amount=Decimal(1000),
        level=None,
        location="fridge",
        expiry_date=None,
    )
    removal.discard_stock(actor=ana, household=household, item=second, reason="spoiled")
    removal.use_stock(actor=ana, household=household, item=first, amount=Decimal(200))
    client.force_login(ana)
    page = client.get(url("history", household)).content.decode()
    assert page.index("Used") < page.index("Discarded") < page.index("Added")
    assert "Spoiled" in page and "200 g" in page and "1 l" in page and "Ana" in page


def test_the_history_never_shows_another_households_events(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    services.add_stock(
        actor=marc,
        household=other_household,
        food=flour,
        amount=Decimal(500),
        level=None,
        location="pantry",
        expiry_date=None,
    )
    client.force_login(ana)
    page = client.get(url("history", household)).content.decode()
    assert "Wheat flour" not in page and 'class="empty-state"' in page
    assert StockEvent.objects.filter(kind=EventKind.SHOPPED).count() == 1
    assert client.get(url("history", other_household)).status_code == 404


def test_the_stock_page_links_to_the_history(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    assert url("history", household) in client.get(url("stock", household)).content.decode()


@pytest.mark.parametrize("known", ["%C2%B2", "%D9%A3", "abc", "-1", "99999999999999999999"])
def test_odd_known_dish_ids_never_cause_an_error(
    client: Client, ana: Any, household: Any, known: str
) -> None:
    client.force_login(ana)
    assert client.get(url("add_dish", household) + f"?known={known}").status_code == 200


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
