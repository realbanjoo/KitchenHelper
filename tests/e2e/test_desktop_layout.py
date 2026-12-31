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


def test_the_frame_and_the_panel_follow_the_screen_width(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    stock = f"{base}/h/{household.pk}/stock/"
    for width in (1920, 1440, 1280, 1100, 1024):
        page = open_page(browser, settings, session, base, width)
        page.goto(stock)
        expect(page.locator("#stock-panel")).to_be_hidden()  # the list has the width to itself
        assert box(page, ".stock-tr")["y"] < 500, width  # and starts in the top of the screen
        layout = box(page, ".layout")
        # no side margins: the page and the header reach the screen edges (only the gutter is left)
        assert layout["x"] <= 32 and layout["x"] + layout["width"] >= width - 32, width
        header = box(page, ".site-header .wrap")
        assert header["x"] <= 1 and header["width"] >= width - 1, width
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        ), width
    page = open_page(browser, settings, session, base, 1440)
    page.goto(f"{base}/h/{household.pk}/plan/")
    page.get_by_role("button", name="Filters").click()
    panel = box(page, "#stock-panel")
    assert panel["x"] > 720 and panel["x"] + panel["width"] >= 1439  # a drawer on the right


def test_phones_and_tablets_keep_one_column_and_the_stock_sheet(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    for width in (320, 360, 390, 414, 768, 1023):
        page = open_page(browser, settings, session, base, width)
        for path in ("stock", "plan"):
            page.goto(f"{base}/h/{household.pk}/{path}/")
            expect(page.locator(".tab-icon").first).to_be_visible()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), (width, path)
            expect(page.locator("#stock-panel")).to_be_hidden()  # a sheet, opened by a button
            expect(page.get_by_role("button", name="Filters")).to_be_visible()
        # a tap on a card's own button still goes to the usual page, not to a pane
        page.goto(f"{base}/h/{household.pk}/stock/")
        if width < 768:
            page.get_by_label("More Milk").click()  # a tap on the row opens its actions
        page.get_by_role("link", name="Use Milk").first.click()
        assert "/used/" in page.url


def names(page: Page) -> list[str]:
    return [t.strip() for t in page.locator(".stock-table .stock-name").all_inner_texts()]


def test_the_stepper_changes_the_quantity_without_a_page_load(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    page = open_page(browser, settings, session, base, 1440)
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.evaluate("window.sameDocument = true")
    milk = page.locator(".stock-tr", has_text="Milk")
    expect(milk.locator(".qty-text")).to_have_text("500 g")
    milk.get_by_role("button", name="Add more: Milk").click()
    expect(milk.locator(".qty-text")).to_have_text("550 g")
    milk.get_by_role("button", name="Use less: Milk").click()
    milk.get_by_role("button", name="Use less: Milk").click()
    expect(milk.locator(".qty-text")).to_have_text("450 g")
    assert page.evaluate("window.sameDocument") is True
    box_ = milk.get_by_role("button", name="Add more: Milk").bounding_box()
    assert box_ is not None and box_["width"] >= 44 and box_["height"] >= 44


def test_the_panel_filters_groups_and_clears_without_a_page_load(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    page = open_page(browser, settings, session, base, 1440)
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.evaluate("window.sameDocument = true")
    assert names(page) == ["Milk", "Wheat flour", "Rice"]
    page.get_by_role("button", name="Filters").click()
    page.locator(
        'input[name="expiry"][value="expired"]'
    ).check()  # nothing is expired: the table empties
    expect(page.get_by_text("Nothing matches these filters.")).to_be_visible()
    page.locator("#stock-panel").get_by_role("link", name="Clear filters").click()
    page.get_by_role("button", name="Filters").click()
    page.locator('input[name="expiry"][value="soon"]').check()
    expect(page.locator('input[name="expiry"][value="soon"]')).to_be_focused()
    expect(page.locator(".table-count")).to_have_text("2 of 3 items")
    assert names(page) == ["Milk", "Wheat flour"]
    page.locator('input[name="group"][value="expiry"]').check()
    expect(page.locator(".group-row th").first).to_contain_text("Use soon")
    page.locator('input[name="density"][value="compact"]').check()
    expect(page.locator(".stock-table")).to_have_attribute("data-density", "compact")
    page.reload()
    expect(page.locator(".stock-table")).to_have_attribute("data-density", "compact")
    page.locator(".table-head").get_by_role(
        "link", name="Clear filters"
    ).click()  # next to the count, panel closed
    page.get_by_role("searchbox").fill("rice")
    expect(page.locator(".stock-name")).to_have_count(1)
    assert names(page) == ["Rice"]


def test_without_the_script_the_panel_is_a_plain_get_form(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    context = browser.new_context(
        viewport={"width": 1440, "height": 900}, java_script_enabled=False
    )
    context.add_cookies([{"name": settings.SESSION_COOKIE_NAME, "value": session, "url": base}])
    page = context.new_page()
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.locator('input[name="expiry"][value="soon"]').check()
    page.get_by_role("button", name=re.compile(r"Show \d+ items")).click()
    assert "expiry=soon" in page.url
    assert names(page) == ["Milk", "Wheat flour"]


def test_the_phone_gets_a_filters_sheet(browser: Browser, live_server: Any, settings: Any) -> None:
    household, session, base = make_household(live_server, settings)
    page = open_page(browser, settings, session, base, 390)
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.get_by_role("button", name="Filters").click()
    expect(page.locator("#stock-panel")).to_be_visible()
    page.locator('input[name="expiry"][value="soon"]').check()
    page.get_by_role("button", name=re.compile("Show 2 items")).click()
    expect(page.locator(".table-count")).to_have_text("2 of 3 items")
    page.get_by_role("button", name="Filters").click()
    page.get_by_role("button", name="Close").click()  # still works after the table was swapped
    expect(page.locator("#stock-panel")).to_be_hidden()
    page.get_by_role("button", name="Filters").click()
    page.keyboard.press("Escape")
    expect(page.locator("#stock-panel")).to_be_hidden()
    assert page.evaluate(
        "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    )
    page.get_by_label("More Milk").click()
    step = page.get_by_role("button", name="Add more: Milk").bounding_box()
    assert step is not None and step["width"] >= 44 and step["height"] >= 44


def test_the_plan_table_filters_in_place_without_reloading_the_page(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    page = open_page(browser, settings, session, base, 1440)
    page.goto(f"{base}/h/{household.pk}/plan/")
    page.evaluate("window.sameDocument = true")
    expect(page.locator(".table-count")).to_have_text("2 of 2 items")
    expect(page.locator(".plan-table .stock-name")).to_have_text(["Pancakes", "Pancakes again"])
    page.locator("#stock-q").fill("again")
    expect(page.locator(".table-count")).to_have_text("1 of 2 items")
    expect(page.locator(".plan-table .stock-name")).to_have_text(["Pancakes again"])
    assert page.evaluate("window.sameDocument") is True  # swapped in place, no page load
    page.get_by_role("link", name="Clear filters").click()
    expect(page.locator(".table-count")).to_have_text("2 of 2 items")


def test_a_long_recipe_name_is_not_squeezed_by_the_facts(
    browser: Browser, live_server: Any, settings: Any
) -> None:
    household, session, base = make_household(live_server, settings)
    recipe = recipe_services.create_recipe(
        actor=get_user_model().objects.get(),
        household=household,
        data=RecipeInput(
            "Sunday pancakes with a rather long name to test wrapping",
            4,
            10,
            20,
            2,
            (IngredientInput("Milk", Decimal(500)),),
            (StepInput("Whisk"),),
            (),
        ),
    )
    for width in (1024, 1100, 1280, 1440):
        page = open_page(browser, settings, session, base, width)
        page.goto(f"{base}/h/{household.pk}/recipes/{recipe.pk}/")
        assert box(page, ".recipe-hero .page-head")["width"] > 400, width
