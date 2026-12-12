"""Tests for the grocery items a household types in by hand."""

from typing import Any

import pytest
from django.test import Client

from groceries import manual
from groceries.errors import InvalidManualItemError
from groceries.models import MAX_MANUAL_ITEMS, ManualGroceryItem
from households.errors import PermissionDeniedError
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

url = app_urls("groceries")


def test_adding_an_item_keeps_the_name_quantity_and_unit(ana: Any, household: Any) -> None:
    item = manual.add_item(
        actor=ana, household=household, name="  Kitchen roll ", quantity="2", unit="packs"
    )
    assert (item.name, item.quantity, item.unit, item.done) == ("Kitchen roll", "2", "packs", False)


def test_quantity_and_unit_are_optional(ana: Any, household: Any) -> None:
    item = manual.add_item(actor=ana, household=household, name="Candles")
    assert (item.quantity, item.unit) == ("", "")


def test_a_blank_name_is_refused(ana: Any, household: Any) -> None:
    with pytest.raises(InvalidManualItemError):
        manual.add_item(actor=ana, household=household, name="   ")


def test_the_number_of_items_is_limited(ana: Any, household: Any) -> None:
    for number in range(MAX_MANUAL_ITEMS):
        ManualGroceryItem.objects.create(household=household, name=f"Item {number}")
    with pytest.raises(InvalidManualItemError):
        manual.add_item(actor=ana, household=household, name="One too many")


def test_a_stranger_cannot_add_an_item(marc: Any, household: Any) -> None:
    with pytest.raises(PermissionDeniedError):
        manual.add_item(actor=marc, household=household, name="Salt")


def test_ticking_and_unticking_an_item(ana: Any, household: Any) -> None:
    item = manual.add_item(actor=ana, household=household, name="Salt")
    assert manual.set_done(actor=ana, household=household, item_id=item.pk, done=True).done
    assert not manual.set_done(actor=ana, household=household, item_id=item.pk, done=False).done


def test_removing_an_item_and_clearing_the_ticked_ones(ana: Any, household: Any) -> None:
    keep = manual.add_item(actor=ana, household=household, name="Keep")
    gone = manual.add_item(actor=ana, household=household, name="Gone")
    done = manual.add_item(actor=ana, household=household, name="Done")
    manual.remove_item(actor=ana, household=household, item_id=gone.pk)
    manual.set_done(actor=ana, household=household, item_id=done.pk, done=True)
    assert manual.clear_done(actor=ana, household=household) == 1
    assert list(ManualGroceryItem.objects.values_list("pk", flat=True)) == [keep.pk]


def test_an_item_of_another_household_is_not_found(
    ana: Any, household: Any, other_household: Any
) -> None:
    item = ManualGroceryItem.objects.create(household=other_household, name="Theirs")
    with pytest.raises(ManualGroceryItem.DoesNotExist):
        manual.remove_item(actor=ana, household=household, item_id=item.pk)


def test_the_page_lists_the_items_even_when_the_plan_needs_nothing(
    client: Client, ana: Any, household: Any
) -> None:
    ManualGroceryItem.objects.create(household=household, name="Kitchen roll", quantity="2")
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    assert "Nothing to buy" in page
    assert "Kitchen roll" in page and "Your own items" in page


def test_adding_through_the_page(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    reply = client.post(
        url("manual_add", household), {"name": "Bin bags", "quantity": "1", "unit": "roll"}
    )
    assert reply.status_code == 302
    assert ManualGroceryItem.objects.get().name == "Bin bags"
    assert "Bin bags" in client.get(url("list", household)).content.decode()


def test_a_blank_name_shows_an_error_and_adds_nothing(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.post(url("manual_add", household), {"name": " "}, follow=True)
    assert not ManualGroceryItem.objects.exists()
    assert "Enter what you need" in page.content.decode()


def test_ticking_removing_and_clearing_through_the_page(
    client: Client, ana: Any, household: Any
) -> None:
    first = ManualGroceryItem.objects.create(household=household, name="One")
    second = ManualGroceryItem.objects.create(household=household, name="Two")
    client.force_login(ana)
    client.post(url("manual_toggle", household, pk=first.pk), {"done": "1"})
    first.refresh_from_db()
    assert first.done
    client.post(url("manual_toggle", household, pk=first.pk), {})
    first.refresh_from_db()
    assert not first.done
    client.post(url("manual_toggle", household, pk=second.pk), {"done": "1"})
    client.post(url("manual_clear", household))
    assert list(ManualGroceryItem.objects.values_list("name", flat=True)) == ["One"]
    client.post(url("manual_remove", household, pk=first.pk))
    assert not ManualGroceryItem.objects.exists()


def test_a_member_of_another_household_gets_a_404(
    client: Client, marc: Any, household: Any, ana: Any
) -> None:
    item = ManualGroceryItem.objects.create(household=household, name="Salt")
    client.force_login(marc)
    assert client.post(url("manual_add", household), {"name": "x"}).status_code == 404
    assert client.post(url("manual_toggle", household, pk=item.pk)).status_code == 404
    assert client.post(url("manual_remove", household, pk=item.pk)).status_code == 404
    assert client.post(url("manual_clear", household)).status_code == 404


def test_a_foreign_item_id_is_a_404(
    client: Client, ana: Any, household: Any, other_household: Any
) -> None:
    item = ManualGroceryItem.objects.create(household=other_household, name="Theirs")
    client.force_login(ana)
    assert client.post(url("manual_remove", household, pk=item.pk)).status_code == 404
    assert ManualGroceryItem.objects.filter(pk=item.pk).exists()


def test_manual_items_do_not_change_the_shopping_signature(
    client: Client, ana: Any, household: Any
) -> None:
    from groceries import queries

    before = queries.grocery_list(household).signature
    ManualGroceryItem.objects.create(household=household, name="Salt")
    assert queries.grocery_list(household).signature == before


def test_an_own_item_shows_the_icon_of_the_food_its_name_means(
    client: Client, ana: Any, household: Any
) -> None:
    from catalog.models import Food

    Food.objects.create(
        key="tomato",
        name_en="Tomato",
        name_fr="Tomate",
        measure_type="count",
        unit="item",
        default_location="pantry",
        aisle="produce",
        icon="tomato",
    )
    manual.add_item(actor=ana, household=household, name="Tomates ")
    manual.add_item(actor=ana, household=household, name="Candles")
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    assert page.count("core/foods/tomato.webp") == 1
    assert page.count("core/foods/basket.webp") == 1
