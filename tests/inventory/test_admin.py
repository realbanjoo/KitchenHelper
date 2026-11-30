"""Tests for the admin site pages of the inventory models."""

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from catalog.measures import MeasureType
from inventory import services, tools
from inventory.models import StockEvent

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

MODELS = ["stockitem", "stockevent", "customingredient", "ownedtool", "knowndish"]


@pytest.fixture
def populated(ana: Any, household: Any, flour: Any, pan: Any) -> None:
    services.add_stock(
        actor=ana,
        household=household,
        ingredient=flour,
        amount=Decimal(500),
        level=None,
        location="pantry",
        expiry_date=None,
    )
    services.add_dish(
        actor=ana,
        household=household,
        name="Lasagna",
        portions=Decimal(2),
        location="fridge",
        expiry_date=None,
    )
    services.create_custom_ingredient(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    tools.set_tool_owned(actor=ana, household=household, tool=pan, owned=True)


@pytest.mark.parametrize("model", MODELS)
def test_admins_can_open_every_inventory_list(
    client: Client, make_admin: Any, populated: None, model: str
) -> None:
    client.force_login(make_admin())
    response = client.get(reverse(f"admin:inventory_{model}_changelist"))
    assert response.status_code == 200


def test_the_stock_list_can_be_searched_by_dish_name(
    client: Client, make_admin: Any, populated: None
) -> None:
    client.force_login(make_admin())
    page = client.get(
        reverse("admin:inventory_stockitem_changelist") + "?q=Lasagna"
    ).content.decode()
    assert "Lasagna" in page


def test_the_history_cannot_be_added_to_edited_or_deleted_in_the_admin(
    client: Client, make_admin: Any, populated: None
) -> None:
    client.force_login(make_admin())
    event = StockEvent.objects.first()
    assert event is not None
    assert client.get(reverse("admin:inventory_stockevent_add")).status_code == 403
    change = reverse("admin:inventory_stockevent_change", args=[event.pk])
    assert client.get(change).status_code == 200  # viewing is fine
    assert client.post(change, {"item_name": "Edited"}).status_code == 403
    assert (
        client.post(
            reverse("admin:inventory_stockevent_delete", args=[event.pk]), {"post": "yes"}
        ).status_code
        == 403
    )
    event.refresh_from_db()
    assert event.item_name != "Edited"


def test_ordinary_users_cannot_open_the_inventory_admin(
    client: Client, ana: Any, populated: None
) -> None:
    client.force_login(ana)
    assert client.get(reverse("admin:inventory_stockitem_changelist")).status_code in (302, 403)
