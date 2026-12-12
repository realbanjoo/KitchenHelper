"""Tests for the review page: pre-filled, editable, applied only when the user saves."""

import re
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from django.utils import timezone

from catalog.measures import Level
from groceries import queries
from inventory import services as inventory_services
from inventory.models import EventKind, OwnedTool, StockEvent, StockItem
from recipes.services import IngredientInput, ToolInput
from tests.groceries.helpers import plan, recipe
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)
url = app_urls("groceries")


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


@pytest.fixture
def trip(ana: Any, household: Any, flour: Any, salt: Any, pan: Any, onion: Any) -> dict[str, Any]:
    """A plan that needs flour, salt and a pan, plus onions.

    The dict also holds the form field names of each line: they come from the line's identity,
    never from its position, so they do not depend on the language.
    """
    bread = recipe(
        ana,
        household,
        "Bread",
        (
            IngredientInput("Wheat flour", D(300)),
            IngredientInput("Salt", None),
            IngredientInput("Onion", D(2)),
        ),
        (ToolInput("Pan", True),),
    )
    plan(household, bread)
    return {
        "salt": f"f_{salt.pk}",
        "flour": f"f_{flour.pk}",
        "meal": f"f_{onion.pk}",
        "tool": "t_pan",
    }


def posted(household: Any, trip: dict[str, Any], **overrides: str) -> dict[str, str]:
    """The fields a browser posts for ``trip``, all ticked, with the suggested values."""
    salt, flour, meal, tool = trip["salt"], trip["flour"], trip["meal"], trip["tool"]
    data = {
        "lines": queries.grocery_list(household).signature,
        f"buy_{salt}": "on",
        f"place_{salt}": "pantry",
        f"buy_{flour}": "on",
        f"amount_{flour}": "1000",
        f"place_{flour}": "pantry",
        f"expiry_{flour}": "2027-12-01",
        f"buy_{meal}": "on",
        f"amount_{meal}": "2",
        f"place_{meal}": "pantry",
        f"expiry_{meal}": "2026-12-04",
        f"buy_{tool}": "on",
    }
    data.update(overrides)
    return data


def test_the_list_is_the_form_with_every_row_unticked_and_the_defaults_in_words(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    assert f'name="amount_{trip["flour"]}" value="1000"' in page and 'value="2027-12-01"' in page
    assert f'name="amount_{trip["salt"]}"' not in page  # salt is by level: no amount
    assert f'name="amount_{trip["meal"]}"' in page and f'name="buy_{trip["tool"]}"' in page
    assert "checked" not in page.split('<form method="post"', 1)[1]  # nothing is ticked yet
    assert f'name="lines" value="{queries.grocery_list(household).signature}"' in page
    assert page.count('class="button"') == 0 and "Add ticked items to stock" in page
    assert "Pantry · expires" in page and "300 g needed · for Bread" in page
    assert "I went shopping" not in page and "Tick all" in page


def test_there_is_no_separate_review_page_any_more(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    response = client.get(url("shop", household) + "?group=recipe")
    assert response.status_code == 301
    assert response["Location"] == url("list", household) + "?group=recipe"


def test_an_empty_list_has_nothing_to_record(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    assert "Nothing to buy" in page and "Add ticked items to stock" not in page


def test_only_ticked_rows_are_recorded_even_when_others_were_edited(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any, salt: Any
) -> None:
    client.force_login(ana)
    data = posted(household, trip)
    for name in ("flour", "meal", "tool"):
        del data[f"buy_{trip[name]}"]
    data[f"amount_{trip['flour']}"] = "250"  # edited but not ticked
    client.post(url("list", household), data)
    assert StockItem.objects.filter(household=household, food=flour).count() == 0
    assert StockItem.objects.filter(household=household, food=salt).count() == 1
    assert not OwnedTool.objects.exists()


def test_the_grouping_is_remembered_and_both_groupings_are_one_form(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    aisle = client.get(url("list", household)).content.decode()
    assert 'name="group" value="aisle" checked' in aisle
    recipe_view = client.get(url("list", household) + "?group=recipe").content.decode()
    assert "<h3>Bread</h3>" in recipe_view and 'name="group" value="recipe" checked' in recipe_view
    again = client.get(url("list", household)).content.decode()
    assert "<h3>Bread</h3>" in again  # remembered in the session
    fields = re.findall(r'name="((?:buy|amount|place|expiry|portions)_[a-z0-9_]+)"', recipe_view)
    assert len(fields) == len(set(fields))  # no field twice, whatever the grouping


def test_saving_the_suggestion_adds_everything_and_clears_the_list(
    client: Client,
    ana: Any,
    household: Any,
    trip: dict[str, Any],
    flour: Any,
    pan: Any,
    onion: Any,
) -> None:
    client.force_login(ana)
    response = client.post(url("list", household), posted(household, trip), follow=True)
    assert response.redirect_chain[-1][0] == url("list", household)
    page = response.content.decode()
    assert "Wheat flour 1 kg" in page and "Onion" in page
    (lot,) = StockItem.objects.filter(household=household, food=flour)
    assert (lot.amount, lot.location) == (D(1000), "pantry")
    assert StockItem.objects.filter(household=household, food=onion).exists()
    assert OwnedTool.objects.filter(household=household, tool=pan).exists()
    assert StockEvent.objects.filter(kind=EventKind.SHOPPED, accepted_default=True).count() >= 1
    assert "Nothing to buy" in page


def test_the_user_can_edit_a_line_and_skip_others(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any
) -> None:
    client.force_login(ana)
    flour_key = trip["flour"]
    data = posted(
        household,
        trip,
        **{
            f"amount_{flour_key}": "250",
            f"place_{flour_key}": "fridge",
            f"expiry_{flour_key}": "2027-01-05",
        },
    )
    del data[f"buy_{trip['tool']}"], data[f"buy_{trip['meal']}"]
    client.post(url("list", household), data)
    (lot,) = StockItem.objects.filter(household=household, food=flour)
    assert (lot.amount, lot.location, lot.expiry_date) == (D(250), "fridge", date(2027, 1, 5))
    assert StockEvent.objects.get(kind=EventKind.SHOPPED, item=lot).accepted_default is False
    assert not OwnedTool.objects.exists()
    left = queries.grocery_list(household)
    assert [tool.label for tool in left.tools] == ["Pan"] and len(
        left.ingredients
    ) == 2  # flour still short, onion


def test_ticking_nothing_is_an_error_and_changes_nothing(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    data = {"lines": queries.grocery_list(household).signature}
    response = client.post(url("list", household), data)
    assert response.status_code == 200 and "Tick what you bought" in response.content.decode()
    assert not StockItem.objects.exists()


def test_a_ticked_line_without_an_amount_keeps_the_input_and_says_what_to_fix(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    data = posted(household, trip, **{f"amount_{trip['flour']}": ""})
    response = client.post(url("list", household), data)
    page = response.content.decode()
    assert response.status_code == 200 and "Please fix the errors below" in page
    assert "Give an amount" in page and 'value="2027-12-01"' in page
    assert f'href="#id_amount_{trip["flour"]}"' in page  # the summary links to the field
    assert 'aria-invalid="true"' in page
    assert not StockItem.objects.exists()


def test_a_list_that_changed_meanwhile_reopens_fresh_and_applies_nothing(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any
) -> None:
    client.force_login(ana)
    stale = posted(household, trip)
    plan(household, recipe(ana, household, "Pie", (IngredientInput("Wheat flour", D(100)),)))
    response = client.post(url("list", household), stale, follow=True)
    assert response.redirect_chain[-1][0] == url("list", household)
    assert "list changed" in response.content.decode()
    assert not StockItem.objects.exists()


def test_saving_twice_applies_it_once(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any
) -> None:
    client.force_login(ana)
    data = posted(household, trip)
    client.post(url("list", household), data)
    client.post(url("list", household), data)
    assert StockItem.objects.filter(household=household, food=flour).count() == 1


def test_a_decimal_comma_is_accepted_in_french_and_names_do_not_depend_on_the_language(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any
) -> None:
    client.force_login(ana)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
    data = posted(household, trip, **{f"amount_{trip['flour']}": "1,5"})
    client.post(url("list", household), data)
    assert StockItem.objects.get(household=household, food=flour).amount == D("1.5")


def test_a_level_ingredient_that_was_out_is_renewed_from_the_page(
    client: Client, ana: Any, household: Any, salt: Any
) -> None:
    inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.OUT,
        location="pantry",
        expiry_date=None,
    )
    client.force_login(ana)
    data = {
        "lines": queries.grocery_list(household).signature,
        f"buy_f_{salt.pk}": "on",
        f"place_f_{salt.pk}": "cellar",
    }
    client.post(url("list", household), data)
    (lot,) = StockItem.objects.filter(household=household, food=salt)
    assert (lot.level, lot.location) == (Level.FULL, "cellar")


def test_only_members_can_open_or_save(
    client: Client, ana: Any, marc: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(marc)
    assert client.get(url("list", household)).status_code == 404
    assert client.post(url("list", household), posted(household, trip)).status_code == 404
    assert not StockItem.objects.exists()


def test_forged_fields_for_lines_that_are_not_on_the_list_are_ignored(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any
) -> None:
    client.force_login(ana)
    data = posted(household, trip, buy_f_9999="on", amount_f_9999="5", buy_t_nope="on")
    client.post(url("list", household), data)
    assert StockItem.objects.filter(household=household).count() == 3  # flour, salt, onion


def test_the_page_uses_a_fixed_number_of_queries(
    client: Client,
    ana: Any,
    household: Any,
    trip: dict[str, Any],
    django_assert_max_num_queries: Any,
) -> None:
    client.force_login(ana)
    client.get(url("list", household))
    with django_assert_max_num_queries(25):
        client.get(url("list", household))


def test_buying_less_than_needed_leaves_the_rest_on_the_list_and_buying_it_finishes(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], flour: Any
) -> None:
    client.force_login(ana)
    only_flour = {
        "lines": queries.grocery_list(household).signature,
        f"buy_{trip['flour']}": "on",
        f"amount_{trip['flour']}": "100",
        f"place_{trip['flour']}": "pantry",
    }
    client.post(url("list", household), only_flour)
    (line,) = [row for row in queries.grocery_list(household).ingredients if row.item == flour]
    assert line.missing == D(200)  # the plan still needs 200 g more

    second = {**only_flour, "lines": queries.grocery_list(household).signature}
    second[f"amount_{trip['flour']}"] = "200"
    client.post(url("list", household), second)
    left = queries.grocery_list(household)
    assert all(row.item != flour for row in left.ingredients)  # shopping alone emptied the shortage


def test_an_error_keeps_the_ticks_and_edits_and_opens_the_failing_details(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    flour = trip["flour"]
    data = posted(household, trip, **{f"expiry_{flour}": "not a date"})
    del data[f"buy_{trip['meal']}"]
    page = client.post(url("list", household), data).content.decode()
    assert "Please fix the errors below" in page and '<details class="shop-more" open>' in page
    assert page.count(" checked") >= 3  # flour, salt and the tool stay ticked
    assert f'href="#id_expiry_{flour}"' in page and 'aria-invalid="true"' in page
    assert not StockItem.objects.exists()


def test_the_list_page_uses_a_fixed_number_of_queries(
    client: Client,
    ana: Any,
    household: Any,
    trip: dict[str, Any],
    django_assert_max_num_queries: Any,
) -> None:
    client.force_login(ana)
    client.get(url("list", household))
    with django_assert_max_num_queries(25):
        client.get(url("list", household) + "?group=recipe")


def test_a_typo_in_a_row_that_is_not_ticked_does_not_block_the_save(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], salt: Any
) -> None:
    client.force_login(ana)
    data = posted(household, trip, **{f"amount_{trip['flour']}": "abc"})
    del data[f"buy_{trip['flour']}"]  # the flour row is not ticked: its typo is ignored
    client.post(url("list", household), data)
    assert StockItem.objects.filter(household=household, food=salt).count() == 1


# --- The table and its filter panel ----------------------------------------------------------


def test_the_list_is_a_table_with_a_filter_panel_outside_the_form(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    assert '<table class="stock-table shop-table"' in page and 'id="stock-filters"' in page
    assert "4 of 4 items" in page
    panel, shop = page.index('id="stock-filters"'), page.index('<form method="post"')
    assert page.index("</dialog>", panel) < shop  # a form is never inside a form


def test_the_panel_shows_only_the_chosen_parts_and_searches_by_name(
    client: Client, ana: Any, household: Any, trip: dict[str, Any]
) -> None:
    client.force_login(ana)
    base = url("list", household)
    tools_only = client.get(base + "?part=tools").content.decode()
    assert (
        f'name="buy_{trip["tool"]}"' in tools_only
        and f'name="amount_{trip["flour"]}"' not in tools_only
    )
    assert "1 of 4 items" in tools_only and "Clear filters" in tools_only
    found = client.get(base + "?q=flou").content.decode()
    assert (
        f'name="amount_{trip["flour"]}"' in found and f'name="amount_{trip["meal"]}"' not in found
    )
    nothing = client.get(base + "?q=zzz").content.decode()
    assert "Nothing matches these filters." in nothing


def test_saving_works_while_a_filter_hides_some_rows(
    client: Client, ana: Any, household: Any, trip: dict[str, Any], salt: Any
) -> None:
    client.force_login(ana)
    data = posted(household, trip)
    for name in ("flour", "meal", "tool"):
        del data[f"buy_{trip[name]}"]
    response = client.post(url("list", household) + "?q=salt", data)
    assert response.status_code == 302 and "q=salt" in response["Location"]
    assert StockItem.objects.filter(household=household, food=salt).count() == 1
