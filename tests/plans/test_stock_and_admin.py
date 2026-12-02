"""Tests for how plans show up on the stock page, in history and in the admin site."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from catalog.models import Food
from inventory import consume
from inventory import queries as stock_queries
from plans.models import Kind, PlanEntry
from recipes.models import Recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


@pytest.fixture
def stew(ana: Any, household: Any) -> Any:
    stew_dish = Food.objects.create(
        key="stew_dish",
        name_en="Lentil stew",
        name_fr="Ragoût",
        measure_type="portions",
        unit="portion",
        default_location="fridge",
    )
    recipe = Recipe.objects.create(
        output_food=stew_dish,
        output_amount=8,
        key="stew",
        name_en="Lentil stew",
        name_fr="Ragoût",
        servings=8,
    )
    consume.add_prepared(
        actor=ana,
        household=household,
        recipe=recipe,
        food=recipe.output_food,
        amount=D(4),
        location="fridge",
        expiry_date=date(2027, 1, 4),
    )
    return recipe


def test_a_prepared_dish_says_which_recipe_it_came_from(
    client: Client, ana: Any, household: Any, stew: Any
) -> None:
    client.force_login(ana)
    page = client.get(
        reverse("inventory:stock", kwargs={"household_id": household.pk})
    ).content.decode()
    assert "from Lentil stew" in page


def test_a_dish_whose_recipe_was_deleted_shows_no_source(
    client: Client, ana: Any, household: Any, stew: Any
) -> None:
    stew.delete()
    client.force_login(ana)
    page = client.get(
        reverse("inventory:stock", kwargs={"household_id": household.pk})
    ).content.decode()
    assert "Lentil stew" in page and "from Lentil stew" not in page


def test_the_stock_list_is_still_one_query_with_prepared_dishes(
    ana: Any, household: Any, stew: Any, django_assert_num_queries: Any
) -> None:
    with django_assert_num_queries(1):
        rows = stock_queries.stock_for_household(household)
    assert rows[0].source == "Lentil stew"


def test_history_names_prepared_portions(
    client: Client, ana: Any, household: Any, stew: Any
) -> None:
    client.force_login(ana)
    page = client.get(
        reverse("inventory:history", kwargs={"household_id": household.pk})
    ).content.decode()
    assert "Prepared" in page and "Lentil stew" in page


@pytest.fixture
def admin_client(client: Client, make_admin: Callable[..., Any]) -> Client:
    client.force_login(make_admin(email="root@example.org"))
    return client


def test_the_admin_lists_plan_items_but_cannot_add_or_change_them(
    admin_client: Client, household: Any
) -> None:
    item = PlanEntry.objects.create(
        household=household, kind=Kind.BOUGHT, title="Pizza", servings=2
    )
    listing = admin_client.get(reverse("admin:plans_planentry_changelist"))
    assert listing.status_code == 200 and "Pizza" in listing.content.decode()
    assert admin_client.get(reverse("admin:plans_planentry_add")).status_code == 403
    page = admin_client.get(reverse("admin:plans_planentry_change", args=[item.pk]))
    assert "_save" not in page.content.decode()


def test_ordinary_members_do_not_see_the_plan_admin(client: Client, ana: Any) -> None:
    client.force_login(ana)
    assert client.get(reverse("admin:plans_planentry_changelist")).status_code in (302, 403)
