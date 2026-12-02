"""Only the quick actions carry the fields that let the phone save them without signal."""

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from inventory import services as inventory_services
from recipes.models import RecipeIngredient
from tests.helpers import app_urls, household_url, planned_cook

pytestmark = [pytest.mark.integration, pytest.mark.django_db]
inventory = app_urls("inventory")
FIELDS = (
    'name="kh_queue"',
    'name="kh_request_id"',
    'name="kh_user"',
    'name="kh_label"',
    'name="kh_occurred_at"',
)


def has_fields(page: str) -> bool:
    return all(field in page for field in FIELDS) and "data-offline-queue" in page


@pytest.fixture
def stock_line(ana: Any, household: Any, flour: Any) -> Any:
    return inventory_services.add_stock(
        actor=ana,
        household=household,
        food=flour,
        amount=Decimal(500),
        level=None,
        location="pantry",
        expiry_date=None,
    )


@pytest.mark.parametrize("name", ["used", "move", "discard"])
def test_the_stock_actions_can_be_saved_offline(
    client: Client, ana: Any, household: Any, stock_line: Any, name: str
) -> None:
    client.force_login(ana)
    page = client.get(inventory(name, household, item_id=stock_line.pk)).content.decode()
    assert has_fields(page)
    assert f'value="{ana.pk}"' in page and inventory("stock", household) in page


def test_the_tool_buttons_can_be_saved_offline(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    page = client.get(inventory("tools", household)).content.decode()
    assert page.count('name="kh_queue"') >= 1 and "data-offline-queue" in page
    add_form = page.split(inventory("tool_add", household))[1].split("</form>")[0]
    assert "kh_queue" in add_form and 'name="kh_create"' in add_form
    assert 'data-label-from="name"' in page


def test_removing_a_plan_item_and_the_shopping_list_can_be_saved_offline(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    entry = planned_cook(household)
    RecipeIngredient.objects.create(recipe=entry.recipe, position=1, food=flour, quantity=100)
    client.force_login(ana)
    remove = client.get(household_url("plans:delete", household, entry_id=entry.pk))
    assert has_fields(remove.content.decode())
    groceries = client.get(household_url("groceries:list", household)).content.decode()
    assert has_fields(groceries)


def test_adding_stock_can_be_saved_offline(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.get(inventory("add", household)).content.decode()
    form = page.split("data-add-form")[1].split("</form>")[0]
    assert has_fields(page) and 'name="food_name"' in form and 'name="food"' in form
    assert inventory("stock", household) in form  # where to go after


def test_editing_stock_can_be_saved_offline(
    client: Client, ana: Any, household: Any, stock_line: Any
) -> None:
    client.force_login(ana)
    page = client.get(inventory("edit", household, item_id=stock_line.pk)).content.decode()
    assert has_fields(page) and inventory("stock", household) in page


def test_planning_and_changing_a_plan_item_can_be_saved_offline(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    add = client.get(household_url("plans:add", household) + "?kind=cook").content.decode()
    assert has_fields(add) and 'name="kh_create"' in add and 'name="kind" value="cook"' in add
    entry = planned_cook(household)
    edit = client.get(household_url("plans:edit", household, entry_id=entry.pk)).content.decode()
    assert has_fields(edit) and 'name="kh_create"' not in edit


def test_recipes_can_be_written_changed_copied_and_deleted_offline(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    from recipes.models import Recipe
    from tests.helpers import recipe_output

    client.force_login(ana)
    new = client.get(household_url("recipes:create", household)).content.decode()
    assert has_fields(new) and 'name="kh_create"' in new and "data-label-from" in new
    mine = Recipe.objects.create(household=household, name_en="Soup", **recipe_output())
    edit = client.get(household_url("recipes:edit", household, recipe_id=mine.pk)).content.decode()
    assert has_fields(edit) and 'name="kh_create"' not in edit
    shared = Recipe.objects.create(
        key="shared_soup", name_en="Shared", name_fr="Partagée", **recipe_output()
    )
    detail = client.get(household_url("recipes:detail", household, recipe_id=shared.pk)).content
    copy_form = detail.decode().split("/copy/")[1].split("</form>")[0]
    assert "kh_queue" in copy_form and 'name="kh_create"' in copy_form
    delete = client.get(household_url("recipes:delete", household, recipe_id=mine.pk))
    assert has_fields(delete.content.decode())


def test_a_food_of_your_own_can_be_created_offline(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(inventory("food_new", household)).content.decode()
    assert has_fields(page) and 'name="kh_create"' in page and "data-label-from" in page


def test_a_dish_can_be_added_offline(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.get(inventory("add_dish", household)).content.decode()
    assert has_fields(page) and 'name="kh_create"' in page and "data-label-from" in page


def test_forms_that_create_or_manage_people_stay_online_only(
    client: Client, ana: Any, household: Any, stock_line: Any
) -> None:
    client.force_login(ana)
    for page in (
        client.get(household_url("households:more", household)),
        client.get(household_url("households:leave", household)),
    ):
        assert "kh_queue" not in page.content.decode()
