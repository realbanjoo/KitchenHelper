"""Tests for the catalog recipes in the Django admin site."""

from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from recipes.models import Recipe
from tests.helpers import recipe_output
from tests.recipes.test_views import make

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def catalog(flour: Any, salt: Any, pan: Any, pot: Any) -> None:
    """The catalog items the tests refer to."""


@pytest.fixture
def admin_client(client: Client, make_admin: Callable[..., Any]) -> Client:
    client.force_login(make_admin(email="root@example.org"))
    return client


def test_only_shared_recipes_are_listed(admin_client: Client, ana: Any, household: Any) -> None:
    Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    make(ana, household, "Private cake")
    page = admin_client.get(reverse("admin:recipes_recipe_changelist")).content.decode()
    assert "Pancakes" in page and "Private cake" not in page


def test_a_household_recipe_cannot_be_opened_in_the_admin(
    admin_client: Client, ana: Any, household: Any
) -> None:
    private = make(ana, household, "Private cake")
    url = reverse("admin:recipes_recipe_change", args=[private.pk])
    assert admin_client.get(url, follow=True).status_code == 200
    assert "Private cake" not in admin_client.get(url, follow=True).content.decode()


def test_the_edit_page_does_not_offer_household_only_fields(admin_client: Client) -> None:
    recipe = Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="P", name_fr="C", servings=4
    )
    page = admin_client.get(
        reverse("admin:recipes_recipe_change", args=[recipe.pk])
    ).content.decode()
    assert "custom_ingredient" not in page and "custom_name" not in page


def admin_data(flour: Any, **overrides: str) -> dict[str, str]:
    data = {
        "key": "porridge",
        "name_en": "Porridge",
        "name_fr": "Porridge",
        "servings": "2",
        "output_food": str(flour.pk),
        "output_amount": "200",
        "ingredients-TOTAL_FORMS": "1",
        "ingredients-INITIAL_FORMS": "0",
        "ingredients-0-position": "1",
        "ingredients-0-food": str(flour.pk),
        "ingredients-0-quantity": "100",
        "steps-TOTAL_FORMS": "0",
        "steps-INITIAL_FORMS": "0",
        "tools-TOTAL_FORMS": "0",
        "tools-INITIAL_FORMS": "0",
    }
    data.update(overrides)
    return data


def test_a_catalog_recipe_can_be_added_with_a_line(admin_client: Client, flour: Any) -> None:
    data = admin_data(flour)
    response = admin_client.post(reverse("admin:recipes_recipe_add"), data)
    assert response.status_code == 302
    recipe = Recipe.objects.get(key="porridge")
    assert recipe.household is None and recipe.ingredients.count() == 1


def test_ordinary_members_cannot_use_the_recipe_admin(client: Client, ana: Any) -> None:
    client.force_login(ana)
    response = client.get(reverse("admin:recipes_recipe_changelist"))
    assert response.status_code in (302, 403)


@pytest.mark.parametrize(
    "bad",
    [
        {"name_fr": ""},
        {"key": ""},
        {"ingredients-0-food": ""},
        {"ingredients-0-quantity": ""},
        {"ingredients-0-measure_en": "pot"},
    ],
)
def test_incomplete_admin_forms_give_a_form_error_not_a_crash(
    admin_client: Client, flour: Any, bad: dict[str, str]
) -> None:
    data = admin_data(flour, **bad)
    if "ingredients-0-food" in bad:
        data["ingredients-0-quantity"] = "5"
    response = admin_client.post(reverse("admin:recipes_recipe_add"), data)
    assert response.status_code == 200 and not Recipe.objects.filter(key="porridge").exists()


def test_a_by_feel_ingredient_takes_no_amount_in_the_admin(admin_client: Client, salt: Any) -> None:
    data = admin_data(salt, **{"ingredients-0-food": str(salt.pk)})
    response = admin_client.post(reverse("admin:recipes_recipe_add"), data)
    assert response.status_code == 200 and not Recipe.objects.filter(key="porridge").exists()
