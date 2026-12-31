"""Tests for the household section tabs (Stock, Plan, Groceries, Recipes, More)."""

import re
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from tests.helpers import household_url as hh

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def current_tab(page: str) -> str | None:
    match = re.search(
        r'<a class="tab" href="[^"]+" aria-current="page">'
        r'(?:<span class="tab-icon">.*?</span>)?([^<]+)</a>',
        page,
        re.S,
    )
    return match.group(1) if match else None


@pytest.mark.parametrize(
    ("name", "tab"),
    [
        ("inventory:stock", "Stock"),
        ("inventory:add", "Stock"),
        ("inventory:history", "Stock"),
        ("recipes:list", "Recipes"),
        ("plans:plan", "Plan"),
        ("groceries:list", "Groceries"),
        ("households:more", "More"),
        ("inventory:tools", "More"),
        ("households:detail", "More"),
    ],
)
def test_household_pages_show_the_tabs_with_the_right_one_current(
    client: Client, ana: Any, household: Any, name: str, tab: str
) -> None:
    client.force_login(ana)
    page = client.get(hh(name, household)).content.decode()
    assert 'class="tabs"' in page
    assert current_tab(page) == tab
    for target in (
        "inventory:stock",
        "plans:plan",
        "groceries:list",
        "households:more",
    ):
        assert f'href="{hh(target, household)}"' in page


def test_recipes_have_their_own_tab_and_are_not_repeated_on_the_more_page(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    bar = client.get(hh("inventory:stock", household)).content.decode()
    assert f'class="tab" href="{hh("recipes:list", household)}"' in bar
    more = client.get(hh("households:more", household)).content.decode()
    assert f'class="card card-link" href="{hh("recipes:list", household)}"' not in more


def test_tools_and_members_are_reached_through_the_more_tab(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    bar = client.get(hh("inventory:stock", household)).content.decode()
    assert f'class="tab" href="{hh("inventory:tools", household)}"' not in bar
    more = client.get(hh("households:more", household)).content.decode()
    assert f'href="{hh("inventory:tools", household)}"' in more
    assert f'href="{hh("households:detail", household)}"' in more
    assert 'class="crumb"' not in more


def test_the_invite_page_is_part_of_the_more_tab(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.post(hh("households:invite", household)).content.decode()
    assert current_tab(page) == "More"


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
    for label in ("Planning", "Courses", "Plus"):
        assert f">{label}<" in page
