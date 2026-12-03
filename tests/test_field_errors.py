"""Every form puts a field's error beside the field, linked to it, and outside its label."""

import re
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from tests.factories import add_stock
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

inventory_url = app_urls("inventory")
recipes_url = app_urls("recipes")


def assert_linked(page: str, field_id: str) -> None:
    """The input says it is invalid and points at an error list that exists, outside any label."""
    tag = re.search(rf"<(?:input|select|textarea)[^>]*\bid=\"{field_id}\"[^>]*>", page)
    assert tag is not None, f"no field {field_id}"
    assert 'aria-invalid="true"' in tag.group(0)
    assert f"{field_id}_error" in tag.group(0)
    assert f'id="{field_id}_error"' in page
    labels = re.findall(r"<label\b.*?</label>", page, flags=re.S)
    assert not any("errorlist" in label for label in labels)
    assert re.search(rf'<label for="{field_id}">', page)


def test_the_sign_in_form(client: Client, ana: Any) -> None:
    page = client.post(
        reverse("accounts:login"), {"username": "ana@example.org", "password": ""}
    ).content.decode()
    assert_linked(page, "id_password")


def test_the_new_household_form(client: Client, ana: Any) -> None:
    client.force_login(ana)
    page = client.post(reverse("households:create"), {"name": ""}).content.decode()
    assert_linked(page, "id_name")


def test_the_recipe_form_header_and_rows(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.post(
        recipes_url("create", household),
        {
            "name": "",
            "servings": "4",
            "ing-TOTAL_FORMS": "1", "ing-INITIAL_FORMS": "0",
            "ing-0-food": "", "ing-0-amount": "5",
            "step-TOTAL_FORMS": "0", "step-INITIAL_FORMS": "0",
            "tool-TOTAL_FORMS": "0", "tool-INITIAL_FORMS": "0",
        },
    ).content.decode()  # fmt: skip
    assert_linked(page, "id_name")
    assert_linked(page, "id_ing-0-food")


def test_a_stock_form(client: Client, ana: Any, household: Any, flour: Any) -> None:
    item = add_stock(ana, household, flour)
    client.force_login(ana)
    page = client.post(
        inventory_url("edit", household, item_id=item.pk), {"amount": "-3", "location": "pantry"}
    ).content.decode()
    assert_linked(page, "id_amount")
