"""Tests for the admin curation pages."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from catalog.models import CatalogChange, Food, Tool
from inventory.models import OwnedTool, StockItem
from recipes.models import Recipe, RecipeIngredient
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def admin_client(client: Client, make_admin: Callable[..., Any]) -> Client:
    client.force_login(make_admin(email="root@example.org"))
    return client


@pytest.fixture
def cheese(household: Any) -> Food:
    food = Food.objects.create(
        household=household,
        name_en="Cheese",
        measure_type="weight",
        unit="g",
        default_location="fridge",
    )
    StockItem.objects.create(
        household=household, food=food, amount=Decimal("500"), location="fridge"
    )
    return food


def test_only_admins_see_curation(client: Client, ana: Any, make_user: Callable[..., Any]) -> None:
    url = reverse("curation:list")
    assert client.get(url).status_code == 302  # to the sign-in page
    client.force_login(ana)
    assert client.get(url).status_code == 302
    client.force_login(make_user(is_staff=True))
    assert client.get(url).status_code == 403


def test_list_tabs_show_custom_items(
    admin_client: Client, cheese: Food, household: Any, flour: Food
) -> None:
    recipe = Recipe.objects.create(household=household, name_en="Gratin", **recipe_output())
    RecipeIngredient.objects.create(recipe=recipe, position=1, food=cheese, quantity=1)
    OwnedTool.objects.create(
        household=household, tool=Tool.objects.create(household=household, name_en="Mandoline")
    )
    url = reverse("curation:list")

    assert "Cheese" in admin_client.get(url).content.decode()
    assert "Gratin" in admin_client.get(url, {"tab": "recipes"}).content.decode()
    assert "Food: Cheese" in admin_client.get(url, {"tab": "recipes"}).content.decode()
    assert "Mandoline" in admin_client.get(url, {"tab": "tools"}).content.decode()
    assert admin_client.get(url, {"tab": "history"}).status_code == 200


def test_promote_previews_then_confirms(admin_client: Client, cheese: Food) -> None:
    url = reverse("curation:promote_food", args=[cheese.pk])
    data = {
        "key": "cheese",
        "name_en": "Cheese",
        "name_fr": "Fromage",
        "measure_type": "weight",
        "aisle": "dairy_eggs",
    }

    shown = admin_client.post(url, {**data, "check": "1"})
    assert "1 stock lines" in shown.content.decode()
    cheese.refresh_from_db()
    assert cheese.household_id is not None

    token = shown.context["preview"].token()
    done = admin_client.post(url, {**data, "confirm": "1", "expected": token})
    assert done.status_code == 302
    cheese.refresh_from_db()
    assert cheese.household_id is None and cheese.key == "cheese"
    assert CatalogChange.objects.count() == 1


def test_promote_shows_a_refusal_as_a_form_error(admin_client: Client, cheese: Food) -> None:
    url = reverse("curation:promote_food", args=[cheese.pk])
    response = admin_client.post(
        url,
        {
            "key": "cheese",
            "name_en": "Cheese",
            "name_fr": "Fromage",
            "measure_type": "volume",
            "aisle": "other",
            "confirm": "1",
        },
    )
    assert response.status_code == 200
    assert "unit" in response.content.decode()
    cheese.refresh_from_db()
    assert cheese.household_id is not None


def test_merge_into_a_catalog_food_with_same_name_foods(
    admin_client: Client, cheese: Food, other_household: Any, flour: Food
) -> None:
    twin = Food.objects.create(
        household=other_household,
        name_en="cheese",
        measure_type="weight",
        unit="g",
        default_location="fridge",
    )
    url = reverse("curation:merge_food", args=[cheese.pk])
    page = admin_client.get(url)
    assert page.status_code == 200
    response = admin_client.post(
        url, {"target": flour.pk, "also": [twin.pk], "confirm": "1", "expected": "1,0,0,0,0,1"}
    )
    # A preview that does not match is refused and nothing moves.
    assert response.status_code == 200
    assert Food.objects.filter(pk=twin.pk).exists()

    checked = admin_client.post(url, {"target": flour.pk, "also": [twin.pk]})
    token = checked.context["preview"].token()
    done = admin_client.post(
        url, {"target": flour.pk, "also": [twin.pk], "confirm": "1", "expected": token}
    )
    assert done.status_code == 302
    assert not Food.objects.filter(pk__in=[cheese.pk, twin.pk]).exists()


def test_promote_recipe_page_lists_blockers_and_promotes(
    admin_client: Client, household: Any, flour: Food, cheese: Food
) -> None:
    recipe = Recipe.objects.create(household=household, name_en="Gratin", **recipe_output())
    line = RecipeIngredient.objects.create(recipe=recipe, position=1, food=cheese, quantity=1)
    url = reverse("curation:promote_recipe", args=[recipe.pk])
    assert "Food: Cheese" in admin_client.get(url).content.decode()

    line.food = flour
    line.save()
    recipe.output_food.household = None
    post = {"key": "gratin", "name_en": "Gratin", "name_fr": "Gratin"}
    assert admin_client.post(url, {**post, "confirm": "1"}).status_code == 200  # no preview yet
    token = admin_client.post(url, post).context["preview"].token()
    done = admin_client.post(url, {**post, "confirm": "1", "expected": token})
    assert done.status_code == 302
    recipe.refresh_from_db()
    assert recipe.key == "gratin" and recipe.household_id is None


def test_promote_tool_page(admin_client: Client, household: Any) -> None:
    OwnedTool.objects.create(
        household=household, tool=Tool.objects.create(household=household, name_en="Mandoline")
    )
    url = reverse("curation:promote_tool")
    assert admin_client.get(url).status_code == 404  # no name given
    post = {
        "name": "Mandoline",
        "key": "mandoline",
        "name_en": "Mandoline",
        "name_fr": "Mandoline",
    }
    token = admin_client.post(url, post).context["preview"].token()
    post = {**post, "confirm": "1", "expected": token}
    assert admin_client.post(url, post).status_code == 302
    assert OwnedTool.objects.get().tool.key == "mandoline"
