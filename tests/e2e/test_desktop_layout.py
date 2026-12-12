"""Browser test of the wide-screen layout: the frame, the rail, the detail pane and its script.

Phones and tablets keep their layout (see test_layout.py for every page at every size).
"""

import re
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food
from households import services as household_services
from inventory import services as inventory_services
from plans.models import PlanEntry
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def make_household(live_server: Any, settings: Any) -> tuple[Any, str, str]:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    foods = {}
    for key, name, days in (("milk", "Milk", 1), ("flour", "Wheat flour", 3), ("rice", "Rice", 30)):
        foods[key] = Food.objects.create(
            key=key,
            name_en=name,
            name_fr=name,
            measure_type="weight",
            unit="g",
            default_location="pantry",
            default_shelf_life_days=days,
            default_pack_size=Decimal(1000),
        )
        inventory_services.add_stock(
            actor=cook,
            household=household,
            food=foods[key],
            amount=Decimal(500),
            level=None,
            location="pantry",
            expiry_date=timezone.localdate() + timedelta(days=days),
        )
    recipe = recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Pancakes",
            4,
            10,
            20,
            2,
            (IngredientInput("Milk", Decimal(100)),),
            (StepInput("Whisk."),),
            (),
        ),
    )
    for title in ("Pancakes", "Pancakes again"):
        PlanEntry.objects.create(
            household=household, kind="cook", recipe=recipe, servings=4, title=title
        )
    session = Client()
    session.force_login(cook)
    return household, session.cookies[settings.SESSION_COOKIE_NAME].value, live_server.url


def open_page(browser: Browser, settings: Any, session: str, base: str, width: int) -> Page:
    context = browser.new_context(viewport={"width": width, "height": 900})
    context.add_cookies([{"name": settings.SESSION_COOKIE_NAME, "value": session, "url": base}])
    return context.new_page()


def box(page: Page, selector: str) -> dict[str, float]:
    found = page.locator(selector).first.bounding_box()
    assert found is not None, selector
    return found


def test_the_frame_rail_and_pane_follow_the_screen_width(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    stock = f"{base}/h/{household.pk}/stock/"
    for width in (1920, 1440, 1280):
        page = open_page(browser, settings, session, base, width)
        page.goto(stock)
        listing, pane, rail = (
            box(page, ".split-list"),
            box(page, ".split-pane"),
            box(page, ".split-rail"),
        )
        assert listing["x"] + listing["width"] <= pane["x"] + 1, width
        assert pane["x"] + pane["width"] <= rail["x"] + 1, width  # the rail is on the right
        layout = box(page, ".layout")
        # no side margins: the page and the header reach the screen edges (only the gutter is left)
        assert layout["x"] <= 32 and layout["x"] + layout["width"] >= width - 32, width
        header = box(page, ".site-header .wrap")
        assert header["x"] <= 1 and header["width"] >= width - 1, width
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )
    for width in (1100, 1024):  # between 64 and 80 rem: no third column, "Use soon" above the list
        page = open_page(browser, settings, session, base, width)
        page.goto(stock)
        rail, listing, pane = (
            box(page, ".split-rail"),
            box(page, ".split-list"),
            box(page, ".split-pane"),
        )
        assert rail["y"] + rail["height"] <= listing["y"] + 1, width
        assert listing["x"] + listing["width"] <= pane["x"] + 1, width


def test_phones_and_tablets_keep_one_column_and_no_pane(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    for width in (320, 360, 390, 414, 768, 1023):
        page = open_page(browser, settings, session, base, width)
        for path in ("stock", "plan"):
            page.goto(f"{base}/h/{household.pk}/{path}/")
            expect(page.locator(".split-pane")).to_be_hidden()
            expect(page.locator(".row-link").first).to_be_hidden()
            expect(page.locator(".tab-icon").first).to_be_hidden()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), (width, path)
            assert box(page, ".split-list .card")["width"] > width * 0.4 or width >= 768
        # a tap on a card's own button still goes to the usual page, not to a pane
        page.goto(f"{base}/h/{household.pk}/stock/")
        page.get_by_role("link", name="Use Milk").first.click()
        assert "/used/" in page.url


def test_choosing_a_row_swaps_the_pane_without_a_page_load(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    page = open_page(browser, settings, session, base, 1440)
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.evaluate("window.sameDocument = true")
    pane = page.locator("#stock-pane")
    expect(pane.get_by_role("heading", name="Milk")).to_be_visible()  # soonest expiry first
    rows = page.locator(".stock-row")
    rows.nth(1).locator("a.row-link").click()
    expect(page.locator("#stock-pane").get_by_role("heading", name="Wheat flour")).to_be_visible()
    assert page.evaluate("window.sameDocument") is True  # no new page was loaded
    assert "item=" in page.url and "fragment" not in page.url
    expect(rows.nth(1)).to_have_class(re.compile(r"is-selected"))
    expect(rows.nth(1).locator("a.row-link")).to_have_attribute("aria-current", "true")
    expect(rows.nth(0).locator("a.row-link")).not_to_have_attribute("aria-current", "true")
    assert page.evaluate("document.activeElement.id") == "stock-pane"  # focus moves to the pane
    page.go_back()
    expect(page.locator("#stock-pane").get_by_role("heading", name="Milk")).to_be_visible()
    page.go_forward()
    expect(page.locator("#stock-pane").get_by_role("heading", name="Wheat flour")).to_be_visible()
    assert page.evaluate("window.sameDocument") is True
    # the pane's actions return to this very line
    page.get_by_role("link", name="Edit").click()
    page.get_by_role("link", name="Cancel").click()
    expect(page.locator("#stock-pane").get_by_role("heading", name="Wheat flour")).to_be_visible()


def test_the_list_keeps_its_scroll_position_when_a_row_is_chosen(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    page = open_page(browser, settings, session, base, 1440)
    page.set_viewport_size({"width": 1440, "height": 700})
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.evaluate("window.scrollTo(0, 60)")
    before = page.evaluate("window.scrollY")
    assert before > 0
    page.locator(".stock-row").nth(2).locator("a.row-link").click(position={"x": 30, "y": 30})
    expect(page.locator("#stock-pane").get_by_role("heading", name="Rice")).to_be_visible()
    assert abs(page.evaluate("window.scrollY") - before) < 5


def test_without_the_script_a_row_is_a_plain_link_to_the_whole_page(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    context = browser.new_context(
        viewport={"width": 1440, "height": 900}, java_script_enabled=False
    )
    context.add_cookies([{"name": settings.SESSION_COOKIE_NAME, "value": session, "url": base}])
    page = context.new_page()
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.locator(".stock-row").nth(1).locator("a.row-link").click()
    assert "item=" in page.url
    expect(page.locator("#stock-pane").get_by_role("heading", name="Wheat flour")).to_be_visible()


def test_the_plan_pane_swaps_and_a_seen_line_opens_offline(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.add_cookies([{"name": settings.SESSION_COOKIE_NAME, "value": session, "url": base}])
    page = context.new_page()
    page.goto(f"{base}/households/")
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.goto(f"{base}/h/{household.pk}/plan/")
    page.evaluate("window.sameDocument = true")
    rows = page.locator(".plan-item")
    expect(
        page.locator("#plan-pane").get_by_role("heading", name="Pancakes", exact=True)
    ).to_be_visible()
    rows.nth(1).locator("a.row-link").click()
    expect(page.locator("#plan-pane").get_by_role("heading", name="Pancakes again")).to_be_visible()
    rows.nth(0).locator("a.row-link").click()
    expect(
        page.locator("#plan-pane").get_by_role("heading", name="Pancakes", exact=True)
    ).to_be_visible()
    page.reload()  # the worker now controls the page, so the next fetches are saved
    rows.nth(1).locator("a.row-link").click()
    expect(page.locator("#plan-pane").get_by_role("heading", name="Pancakes again")).to_be_visible()
    page.wait_for_timeout(500)
    context.set_offline(True)
    page.evaluate("window.sameDocument = true")
    rows.nth(1).locator("a.row-link").click()  # seen before: opens from the saved copy
    expect(page.locator("#plan-pane").get_by_role("heading", name="Pancakes again")).to_be_visible()
    assert page.evaluate("window.sameDocument") is True
