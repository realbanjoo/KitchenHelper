"""Tests for the household section tabs (Stock, Tools, Members)."""

import re
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def hh(name: str, household: Any, **kwargs: Any) -> str:
    return reverse(name, kwargs={"household_id": household.pk, **kwargs})


def current_tab(page: str) -> str | None:
    match = re.search(r'<a class="tab" href="[^"]+" aria-current="page">([^<]+)</a>', page)
    return match.group(1) if match else None


@pytest.mark.parametrize(
    ("name", "tab"),
    [
        ("inventory:stock", "Stock"),
        ("inventory:add", "Stock"),
        ("inventory:history", "Stock"),
        ("inventory:add_dish", "Stock"),
        ("recipes:list", "Recipes"),
        ("plans:plan", "Plan"),
        ("inventory:tools", "Tools"),
        ("households:detail", "Members"),
    ],
)
def test_household_pages_show_the_tabs_with_the_right_one_current(
    client: Client, ana: Any, household: Any, name: str, tab: str
) -> None:
    client.force_login(ana)
    page = client.get(hh(name, household)).content.decode()
    assert 'class="tabs"' in page
    assert current_tab(page) == tab
    for target in ("inventory:stock", "recipes:list", "inventory:tools", "households:detail"):
        assert f'href="{hh(target, household)}"' in page


def test_the_invite_page_is_part_of_the_members_tab(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.post(hh("households:invite", household)).content.decode()
    assert current_tab(page) == "Members"


def test_pages_outside_a_household_and_confirmation_pages_have_no_tabs(
    client: Client, ana: Any, marc: Any, household: Any
) -> None:
    client.force_login(ana)
    assert 'class="tabs"' not in client.get(reverse("households:list")).content.decode()
    leave = hh("households:leave", household)
    assert 'class="tabs"' not in client.get(leave).content.decode()


def test_the_tabs_are_named_in_french(client: Client, ana: Any, household: Any) -> None:
    ana.language = "fr"
    ana.save()
    client.force_login(ana)
    page = client.get(hh("inventory:stock", household)).content.decode()
    assert ">Recettes<" in page and ">Outils<" in page and ">Membres<" in page
