"""Tests for the household tool list: rules and pages."""

import re
from typing import Any

import pytest
from django.test import Client
from django.utils import translation

from households.errors import PermissionDeniedError
from inventory import tools
from inventory.errors import DuplicateNameError, InvalidQuantityError, ItemNotFoundError
from inventory.models import OwnedTool
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def own(actor: Any, household: Any, tool: Any, owned: bool = True) -> None:
    tools.set_tool_owned(actor=actor, household=household, tool=tool, owned=owned)


def test_owning_a_tool_is_idempotent_and_can_be_undone(ana: Any, household: Any, pan: Any) -> None:
    own(ana, household, pan)
    own(ana, household, pan)
    assert OwnedTool.objects.filter(household=household, tool=pan).count() == 1
    own(ana, household, pan, owned=False)
    own(ana, household, pan, owned=False)
    assert not OwnedTool.objects.exists()


def test_the_list_shows_catalog_tools_first_then_custom_ones_with_ownership(
    ana: Any, household: Any, pan: Any, pot: Any
) -> None:
    own(ana, household, pot)
    tools.add_custom_tool(actor=ana, household=household, name="Mandoline")
    with translation.override("en"):
        rows = tools.tools_for_household(household)
    assert [(r.label, r.owned, r.custom) for r in rows] == [
        ("Pan", False, False),
        ("Pot", True, False),
        ("Mandoline", True, True),
    ]


def test_tool_names_follow_the_active_language(ana: Any, household: Any, pan: Any) -> None:
    with translation.override("fr"):
        assert tools.tools_for_household(household)[0].label == "Poêle"


def test_custom_tools_are_added_removed_and_must_be_new(ana: Any, household: Any, pan: Any) -> None:
    mandoline = tools.add_custom_tool(actor=ana, household=household, name="  Mandoline ")
    assert mandoline.tool.name_en == "Mandoline"
    assert mandoline.tool.household_id == household.pk
    with pytest.raises(DuplicateNameError):
        tools.add_custom_tool(actor=ana, household=household, name="mandoline")
    with pytest.raises(DuplicateNameError, match="list"):
        tools.add_custom_tool(
            actor=ana, household=household, name="POÊLE"
        )  # a catalog name in French
    with pytest.raises(InvalidQuantityError):
        tools.add_custom_tool(actor=ana, household=household, name="   ")
    tools.remove_custom_tool(actor=ana, household=household, tool_id=mandoline.pk)
    assert not OwnedTool.objects.filter(tool__name_en="Mandoline").exists()


def test_removing_a_tool_of_another_household_or_a_catalog_tool_is_refused(
    ana: Any, marc: Any, household: Any, other_household: Any, pan: Any
) -> None:
    theirs = tools.add_custom_tool(actor=marc, household=other_household, name="Wok ring")
    with pytest.raises(ItemNotFoundError):
        tools.remove_custom_tool(actor=ana, household=household, tool_id=theirs.pk)
    own(ana, household, pan)
    catalog_row = OwnedTool.objects.get(household=household, tool=pan)
    with pytest.raises(ItemNotFoundError):
        tools.remove_custom_tool(actor=ana, household=household, tool_id=catalog_row.pk)


def test_outsiders_cannot_change_the_tool_list(marc: Any, household: Any, pan: Any) -> None:
    with pytest.raises(PermissionDeniedError):
        own(marc, household, pan)
    with pytest.raises(PermissionDeniedError):
        tools.add_custom_tool(actor=marc, household=household, name="Spoon")


def test_one_household_does_not_see_anothers_tools(
    ana: Any, marc: Any, household: Any, other_household: Any, pan: Any
) -> None:
    own(marc, other_household, pan)
    tools.add_custom_tool(actor=marc, household=other_household, name="Wok ring")
    assert [r.owned for r in tools.tools_for_household(household)] == [False]


# --- Pages -----------------------------------------------------------------------------------


url = app_urls("inventory")


def test_the_tools_page_lists_every_catalog_tool_and_how_many_are_owned(
    client: Client, ana: Any, household: Any, pan: Any, pot: Any
) -> None:
    own(ana, household, pan)
    client.force_login(ana)
    page = client.get(url("tools", household)).content.decode()
    assert "Pan" in page and "Pot" in page
    assert "You own 1 of 2 tools." in page


def test_the_toggle_sets_the_state_the_form_asks_for(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    toggle = url("tool_toggle", household, key="pan")
    assert client.post(toggle, {"owned": "1"})["Location"] == url("tools", household)
    assert OwnedTool.objects.filter(household=household, tool=pan).exists()
    client.post(toggle, {"owned": "0"})
    assert not OwnedTool.objects.exists()
    assert client.get(toggle).status_code == 405
    assert client.post(url("tool_toggle", household, key="nope")).status_code == 404


def test_custom_tools_are_added_and_removed_from_the_page(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    client.post(url("tool_add", household), {"name": "Mandoline"})
    custom = OwnedTool.objects.get()
    assert "Mandoline" in client.get(url("tools", household)).content.decode()
    client.post(url("tool_remove", household, tool_id=custom.pk))
    assert not OwnedTool.objects.exists()


def test_a_duplicate_custom_tool_shows_a_message(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    client.post(url("tool_add", household), {"name": "Mandoline"})
    page = client.post(
        url("tool_add", household), {"name": "mandoline"}, follow=True
    ).content.decode()
    assert "already have something" in page
    assert OwnedTool.objects.count() == 1


def test_the_tools_pages_are_private_to_the_household(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any, pan: Any
) -> None:
    client.force_login(ana)
    assert client.get(url("tools", other_household)).status_code == 404
    assert client.post(url("tool_toggle", other_household, key="pan")).status_code == 404
    assert not OwnedTool.objects.exists()


def test_admins_can_open_any_households_tools(
    client: Client, make_admin: Any, household: Any
) -> None:
    client.force_login(make_admin())
    assert client.get(url("tools", household)).status_code == 200


def test_custom_tool_names_and_the_number_of_custom_tools_are_limited(
    ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from inventory.errors import LimitReachedError

    with pytest.raises(InvalidQuantityError):
        tools.add_custom_tool(actor=ana, household=household, name="x" * 121)
    monkeypatch.setattr(tools, "MAX_CUSTOM_TOOLS", 1)
    tools.add_custom_tool(actor=ana, household=household, name="Mandoline")
    with pytest.raises(LimitReachedError):
        tools.add_custom_tool(actor=ana, household=household, name="Whisk")


def test_a_very_long_search_text_is_cut_and_never_breaks_the_page(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("add", household) + "?q=" + "a" * 5000)
    assert page.status_code == 200
    box = re.search(r'name="q" value="(a*)"', page.content.decode())
    assert box is not None and len(box.group(1)) == 100


def test_each_tool_is_one_toggle_that_says_whether_you_have_it(
    client: Client, ana: Any, household: Any, pan: Any, pot: Any
) -> None:
    own(ana, household, pan)
    tools.add_custom_tool(actor=ana, household=household, name="Mandoline")
    client.force_login(ana)
    page = client.get(url("tools", household)).content.decode()
    assert 'aria-pressed="true"' in page  # the pan is owned
    assert 'aria-pressed="false"' in page  # the pot is not
    assert "I have this" in page and "I do not have this" in page
    assert 'name="owned" value="0"' in page and 'name="owned" value="1"' in page
    assert ">Remove tool<" in page
    assert "I have it" not in page and "I don't have it" not in page
    assert 'enterkeyhint="done"' in page
