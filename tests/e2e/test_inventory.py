"""Browser test of the inventory journey on a phone-sized screen.

Add stock from the catalog in two taps, use some, add a level item, throw it away, look at the
history and the tool list, and check that no page forces sideways scrolling at 320 px.
"""

from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food, Tool
from households import services as household_services

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PASSWORD = "household-cook-passphrase-52"


def assert_no_sideways_scroll(page: Page, label: str) -> None:
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1], f"{label} is wider than the screen: {widths}"


def test_the_inventory_journey_works_in_a_real_browser(browser: Browser, live_server: Any) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password=PASSWORD
    )
    household_services.create_household(creator=cook, name="Casa Dupont")
    Food.objects.create(
        key="flour",
        name_en="Wheat flour",
        name_fr="Farine de blé",
        measure_type="weight",
        unit="g",
        default_location="pantry",
        default_shelf_life_days=365,
        default_pack_size=Decimal("1000"),
    )
    Food.objects.create(
        key="salt",
        name_en="Salt",
        name_fr="Sel",
        measure_type="level",
        unit="level",
        default_location="pantry",
    )
    Tool.objects.create(key="pan", name_en="Pan", name_fr="Poêle")

    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "ana@example.org")
    page.fill('input[name="password"]', PASSWORD)
    page.click('main button[type="submit"]')
    page.get_by_role("link", name="Casa Dupont").click()
    expect(page.get_by_role("heading", name="Nothing in stock yet")).to_be_visible()

    # Add flour: search, tap the result, accept the pre-filled values.
    page.get_by_role("link", name="Add your first item").click()
    page.fill('input[name="q"]', "farine")
    page.get_by_role("button", name="Search").click()
    page.get_by_role("link", name="Wheat flour").click()
    expect(page.locator('input[name="amount"]')).to_have_value("1000")
    page.get_by_role("button", name="Add to stock").click()
    expect(page.get_by_text("1 kg", exact=True).first).to_be_visible()

    # Use 200 g.
    page.get_by_label("More Wheat flour").click()  # a tap on the row opens its actions
    page.get_by_role("link", name="Use Wheat flour").click()
    page.fill('input[name="amount"]', "200")
    page.get_by_role("button", name="Use", exact=True).click()
    expect(page.get_by_text("800 g", exact=True).first).to_be_visible()

    # Add a level item and throw it away with a reason.
    page.get_by_role("link", name="Add to stock").click()
    page.fill('input[name="q"]', "salt")
    page.get_by_role("button", name="Search").click()
    page.get_by_role("link", name="Salt").click()
    page.select_option('select[name="level"]', "a_bit")
    page.get_by_role("button", name="Add to stock").click()
    expect(page.get_by_text("A bit left", exact=True)).to_be_visible()
    page.get_by_label("More Salt").click()
    page.get_by_role("link", name="Throw away Salt").click()
    page.select_option('select[name="reason"]', "spoiled")
    page.get_by_role("button", name="Throw away").click()
    expect(page.get_by_text("A bit left", exact=True)).to_have_count(0)

    # The history remembers it.
    page.get_by_role("link", name="History").click()
    expect(page.locator(".badge", has_text="Discarded")).to_be_visible()
    expect(page.get_by_text("Salt", exact=True).first).to_be_visible()
    expect(page.get_by_text("Spoiled").first).to_be_visible()

    # Tools: tick the pan.
    page.get_by_role("link", name="More", exact=True).click()
    page.get_by_role("link", name="Tools").click()
    page.get_by_role("button", name="Pan").click()
    expect(page.get_by_role("button", name="Pan")).to_have_attribute("aria-pressed", "true")

    # Nothing forces sideways scrolling on the smallest phones.
    page.set_viewport_size({"width": 320, "height": 640})
    for label in ("More", "Stock"):
        page.locator("nav.tabs").get_by_role("link", name=label, exact=True).click()
        assert_no_sideways_scroll(page, label)
    page.get_by_role("link", name="Add to stock").click()
    assert_no_sideways_scroll(page, "Add to stock")
    page.close()
