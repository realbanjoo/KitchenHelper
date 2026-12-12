"""Tests for the stock pages: list, add, edit, use, move and discard."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from catalog.measures import Level, MeasureType
from catalog.models import Food
from inventory import services
from inventory.models import EventKind, StockEvent, StockItem
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


url = app_urls("inventory")


def put(
    actor: Any, household: Any, ingredient: Any, days: int | None = 30, **extra: Any
) -> StockItem:
    values: dict[str, Any] = {
        "amount": Decimal("500") if ingredient.measure_type != "level" else None,
        "level": Level.FULL if ingredient.measure_type == "level" else None,
        "location": "pantry",
        "expiry_date": None if days is None else timezone.localdate() + timedelta(days=days),
    }
    values.update(extra)
    return services.add_stock(actor=actor, household=household, food=ingredient, **values)


# --- The list --------------------------------------------------------------------------------


def test_the_stock_list_needs_a_sign_in(client: Client, household: Any) -> None:
    response = client.get(url("stock", household))
    assert response.status_code == 302 and response["Location"].startswith(
        reverse("accounts:login")
    )


def test_members_see_their_stock_soonest_expiry_first(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any, salt: Any
) -> None:
    put(ana, household, flour, 300)
    put(ana, household, milk, 1, location="fridge")
    put(ana, household, salt, None)
    client.force_login(ana)
    page = client.get(url("stock", household)).content.decode()
    assert page.index("Milk") < page.index("Wheat flour") < page.index("Salt")


def test_expired_and_expiring_lines_stand_out_with_words_not_only_colour(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any, onion: Any
) -> None:
    put(ana, household, flour, 300)
    put(ana, household, milk, -2)
    put(ana, household, onion, 2)
    client.force_login(ana)
    page = client.get(url("stock", household)).content.decode()
    assert "expiry-expired" in page and "expired 2 days ago" in page
    assert "expiry-soon" in page and "expires in 2 days" in page
    # Once on the line and once in the detail pane that shows the first line on a wide screen.
    assert page.count('class="expiry expiry-expired"') == 2 and "is-expired" in page


def test_another_households_stock_is_never_shown_and_outsiders_get_a_404(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any, flour: Any, milk: Any
) -> None:
    put(marc, other_household, milk)
    put(ana, household, flour)
    client.force_login(ana)
    assert "Milk" not in client.get(url("stock", household)).content.decode()
    assert client.get(url("stock", other_household)).status_code == 404


def test_admins_can_open_any_households_stock(
    client: Client, make_admin: Any, household: Any, other_household: Any
) -> None:
    client.force_login(make_admin())
    assert client.get(url("stock", household)).status_code == 200
    assert client.get(url("stock", other_household)).status_code == 200


def test_the_place_filter_and_the_empty_state(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any
) -> None:
    client.force_login(ana)
    assert 'class="empty-state"' in client.get(url("stock", household)).content.decode()
    put(ana, household, flour)
    put(ana, household, milk, location="fridge")
    page = client.get(url("stock", household) + "?where=fridge").content.decode()
    assert "Milk" in page and "Wheat flour" not in page


# --- Adding ----------------------------------------------------------------------------------


def test_the_search_finds_foods_in_either_language_and_hides_water(
    client: Client, ana: Any, household: Any, flour: Any, water: Any
) -> None:
    client.force_login(ana)
    assert "Wheat flour" in client.get(url("add", household) + "?q=FARINE").content.decode()
    page = client.get(url("add", household) + "?q=eau").content.decode()
    assert "Water" not in page and "Eau" not in page


def test_the_search_offers_the_households_own_foods(
    client: Client, ana: Any, household: Any
) -> None:
    custom = services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    client.force_login(ana)
    page = client.get(url("add", household)).content.decode()
    assert "Zaatar" in page and url("add_food", household, food_id=custom.pk) in page


def test_the_add_form_arrives_filled_with_the_catalog_defaults(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("add_food", household, food_id=flour.pk)).content.decode()
    expiry = timezone.localdate() + timedelta(days=365)
    assert 'value="1000"' in page and expiry.isoformat() in page
    assert 'value="pantry" selected' in page
    assert "Add to stock" in page


def test_saving_the_defaults_unchanged_is_recorded_as_accepted(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    expiry = (timezone.localdate() + timedelta(days=365)).isoformat()
    response = client.post(
        url("add_food", household, food_id=flour.pk),
        {"amount": "1000", "location": "pantry", "expiry_date": expiry},
    )
    assert response["Location"] == url("stock", household)
    assert StockItem.objects.get().amount == Decimal("1000")
    assert StockEvent.objects.get(kind=EventKind.SHOPPED).accepted_default is True
    assert "Added" in client.get(response["Location"]).content.decode()


def test_changing_a_value_is_recorded_as_not_accepted(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    client.post(
        url("add_food", household, food_id=flour.pk),
        {"amount": "750", "location": "cellar", "expiry_date": ""},
    )
    assert StockEvent.objects.get().accepted_default is False


def test_a_bad_entry_shows_the_form_again_with_an_error_and_saves_nothing(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    response = client.post(
        url("add_food", household, food_id=flour.pk),
        {"amount": "lots", "location": "pantry", "expiry_date": ""},
    )
    assert response.status_code == 200 and "errorlist" in response.content.decode()
    assert StockItem.objects.count() == 0


def test_always_available_unknown_and_foreign_foods_are_a_404(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any, water: Any
) -> None:
    theirs = Food.objects.create(
        household=other_household,
        name_en="Secret sauce",
        measure_type="volume",
        unit="ml",
        default_location="fridge",
    )
    client.force_login(ana)
    assert client.get(url("add_food", household, food_id=water.pk)).status_code == 404
    assert client.get(url("add_food", household, food_id=999999)).status_code == 404
    assert client.get(url("add_food", household, food_id=theirs.pk)).status_code == 404


def test_a_level_food_asks_how_much_is_left(
    client: Client, ana: Any, household: Any, salt: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("add_food", household, food_id=salt.pk)).content.decode()
    assert "How much is left" in page and 'name="amount"' not in page
    client.post(
        url("add_food", household, food_id=salt.pk),
        {"level": "a_bit", "location": "pantry", "expiry_date": ""},
    )
    assert StockItem.objects.get().level == "a_bit"


def test_a_household_food_can_be_stocked(client: Client, ana: Any, household: Any) -> None:
    custom = Food.objects.create(
        household=household,
        name_en="Zaatar",
        measure_type="weight",
        unit="g",
        default_location="pantry",
    )
    client.force_login(ana)
    client.post(
        url("add_food", household, food_id=custom.pk),
        {"amount": "80", "location": "pantry", "expiry_date": ""},
    )
    assert StockItem.objects.get().food == custom


# --- Edit, use, move, discard ----------------------------------------------------------------


@pytest.fixture
def line(ana: Any, household: Any, flour: Any) -> StockItem:
    return put(ana, household, flour, 30)


def test_each_item_page_shows_the_item_and_hides_other_households_lines(
    client: Client,
    ana: Any,
    marc: Any,
    household: Any,
    other_household: Any,
    flour: Any,
    line: StockItem,
) -> None:
    theirs = put(marc, other_household, flour)
    client.force_login(ana)
    for name in ("edit", "used", "move", "discard"):
        assert "Wheat flour" in client.get(url(name, household, item_id=line.pk)).content.decode()
        assert client.get(url(name, household, item_id=theirs.pk)).status_code == 404
        assert client.get(url(name, other_household, item_id=line.pk)).status_code == 404


def test_editing_saves_the_new_values(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    response = client.post(
        url("edit", household, item_id=line.pk),
        {"amount": "750", "location": "cellar", "expiry_date": "2027-06-01", "note": "opened"},
    )
    assert response["Location"] == url("stock", household)
    line.refresh_from_db()
    assert (line.amount, line.location, line.expiry_date, line.note) == (
        Decimal("750"),
        "cellar",
        date(2027, 6, 1),
        "opened",
    )


def test_using_asks_how_much_with_the_whole_remainder_ready(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    page = client.get(url("used", household, item_id=line.pk)).content.decode()
    assert 'value="500"' in page and "Use all" in page
    client.post(url("used", household, item_id=line.pk), {"amount": "200"})
    line.refresh_from_db()
    assert line.amount == Decimal("300")


def test_used_it_all_removes_the_line_in_one_tap(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    client.post(url("used", household, item_id=line.pk), {"all": "1"})
    assert not StockItem.objects.exists()


def test_using_too_much_shows_a_message_and_changes_nothing(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    response = client.post(url("used", household, item_id=line.pk), {"amount": "900"})
    assert "not that much left" in response.content.decode()
    line.refresh_from_db()
    assert line.amount == Decimal("500")


def test_a_level_item_steps_down_with_one_tap(
    client: Client, ana: Any, household: Any, salt: Any
) -> None:
    item = put(ana, household, salt)
    client.force_login(ana)
    page = client.get(url("used", household, item_id=item.pk)).content.decode()
    assert "Lower the level" in page
    client.post(url("used", household, item_id=item.pk), {})
    item.refresh_from_db()
    assert item.level == "a_lot"


def test_moving_part_of_a_line_to_the_freezer_with_a_new_date(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    client.post(
        url("move", household, item_id=line.pk),
        {"location": "freezer", "expiry_date": "2027-09-01", "portions": "200"},
    )
    assert sorted(StockItem.objects.values_list("location", "amount")) == [
        ("freezer", Decimal("200")),
        ("pantry", Decimal("300")),
    ]


def test_discarding_asks_why_and_records_it(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    assert (
        "Why? (optional)" in client.get(url("discard", household, item_id=line.pk)).content.decode()
    )
    client.post(url("discard", household, item_id=line.pk), {"reason": "spoiled"})
    assert not StockItem.objects.exists()
    assert StockEvent.objects.get(kind=EventKind.DISCARDED).reason == "spoiled"


def test_a_line_deleted_before_submitting_gives_a_not_found_page_not_a_crash(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    page_url = url("discard", household, item_id=line.pk)
    client.get(page_url)
    line.delete()
    assert client.post(page_url, {"reason": "spoiled"}).status_code == 404


def test_outsiders_cannot_change_stock(
    client: Client, ana: Any, marc: Any, household: Any, line: StockItem
) -> None:
    client.force_login(marc)
    assert client.post(url("used", household, item_id=line.pk), {"all": "1"}).status_code == 404
    assert client.post(url("add_food", household, food_id=line.food_id), {}).status_code == 404
    assert StockItem.objects.filter(pk=line.pk).exists()


def test_the_row_actions_are_named_after_what_they_do(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    page = client.get(url("stock", household)).content.decode()
    for label in (">Use<", ">Move<", ">Edit<", ">Throw away<"):
        assert label in page
    assert ">Used<" not in page


def test_the_use_page_has_a_primary_use_button_before_use_all_so_enter_uses_the_typed_amount(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    page = client.get(url("used", household, item_id=line.pk)).content.decode()
    assert page.index(">Use<") < page.index(">Use all<")
    assert "Use Wheat flour" in page and "Amount used (g)" in page


def test_search_and_amount_fields_ask_the_phone_keyboard_for_the_right_enter_key(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    search = client.get(url("add", household)).content.decode()
    assert 'type="search"' in search and 'enterkeyhint="search"' in search
    add = client.get(url("add_food", household, food_id=flour.pk)).content.decode()
    assert 'enterkeyhint="done"' in add


def test_the_reason_for_throwing_away_is_optional(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    page = client.get(url("discard", household, item_id=line.pk)).content.decode()
    assert "No reason" in page
    client.post(url("discard", household, item_id=line.pk), {"reason": ""})
    assert not StockItem.objects.exists()
    assert StockEvent.objects.get(kind=EventKind.DISCARDED).reason == ""


def test_a_forged_reason_is_still_refused(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    response = client.post(url("discard", household, item_id=line.pk), {"reason": "because"})
    assert response.status_code == 200 and StockItem.objects.exists()


def test_history_shows_no_reason_when_none_was_given(
    client: Client, ana: Any, household: Any, line: StockItem
) -> None:
    client.force_login(ana)
    client.post(url("discard", household, item_id=line.pk), {"reason": ""})
    page = client.get(url("history", household)).content.decode()
    assert "Discarded" in page and "Spoiled" not in page and "Expired" not in page


def test_the_place_chips_keep_the_use_soon_filter(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("stock", household) + "?use=1").content.decode()
    assert "?where=pantry&amp;use=1" in page
    plain = client.get(url("stock", household)).content.decode()
    assert "?where=pantry&amp;use" not in plain and '?where=pantry"' in plain


# --- The detail pane beside the list (wide screens) ------------------------------------------


def test_the_pane_shows_the_first_line_unless_item_names_another(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any
) -> None:
    soon = put(ana, household, milk, 1, location="fridge")
    later = put(ana, household, flour, 300)
    client.force_login(ana)
    first = client.get(url("stock", household)).content.decode()
    assert f'data-item="{soon.pk}"' in first and 'id="stock-pane"' in first
    assert first.split('id="stock-pane"')[1].split("</section>")[0].count("Milk") == 1
    other = client.get(url("stock", household) + f"?item={later.pk}").content.decode()
    pane = other.split('id="stock-pane"')[1].split("</section>")[0]
    assert "Wheat flour" in pane and "Milk" not in pane
    assert f'class="card stock-row is-selected" data-item="{later.pk}"' in other.replace(
        " is-expired", ""
    ).replace(" is-soon", "")
    # an unknown or foreign line is ignored on the page: the first line is shown
    unknown = client.get(url("stock", household) + "?item=99999").content.decode()
    assert f'data-item="{soon.pk}"' in unknown.split('id="stock-pane"')[1][:200]


def test_the_fragment_is_the_pane_alone_and_matches_the_page(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any
) -> None:
    put(ana, household, milk, 1, location="fridge")
    later = put(ana, household, flour, 300)
    client.force_login(ana)
    fragment = client.get(url("stock", household) + f"?item={later.pk}&fragment=1")
    body = fragment.content.decode()
    assert fragment.status_code == 200 and "<html" not in body and "Wheat flour" in body
    page = client.get(url("stock", household) + f"?item={later.pk}").content.decode()
    pane = page[
        page.index('<section class="stock-pane"') : page.index(
            "</section>", page.index('<section class="stock-pane"')
        )
        + len("</section>")
    ]
    assert pane.strip() == body.strip()
    # "back" from the pane's actions returns to the page, never to the fragment
    assert "fragment" not in body and f"item%3D{later.pk}" in body


def test_the_fragment_never_shows_another_households_line(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    foreign = put(marc, other_household, flour, 300)
    client.force_login(ana)
    assert client.get(url("stock", household) + f"?item={foreign.pk}&fragment=1").status_code == 404
    page = client.get(url("stock", household) + f"?item={foreign.pk}").content.decode()
    assert f'data-item="{foreign.pk}"' not in page
    client.force_login(marc)
    assert client.get(url("stock", household) + "?fragment=1").status_code == 404


def test_the_view_passes_the_filter_groups_and_counts_and_ignores_unknown_values(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any, other_household: Any, marc: Any
) -> None:
    put(ana, household, flour, 20)
    put(ana, household, milk, 2, location="fridge")
    put(marc, other_household, flour, 2, location="fridge")
    client.force_login(ana)
    response = client.get(url("stock", household) + "?place=fridge&place=moon&sort=zzz&where=x")
    context = response.context
    assert [r.label for r in context["rows"]] == ["Milk"]
    assert context["panel"].places == {"fridge"}
    assert context["counts"].total == 2 and context["counts"].shown == 1
    assert [r.label for r in context["grouped"].pinned] == ["Milk"]
    old_link = client.get(url("stock", household) + "?where=pantry")
    assert [r.label for r in old_link.context["rows"]] == ["Wheat flour"]
