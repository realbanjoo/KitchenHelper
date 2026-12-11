"""Browser test: after a visit, every tab and the action pages open without a connection."""

from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, expect

from catalog.models import Food
from households import services as household_services
from inventory import services as inventory_services
from tests.e2e.saved_pages import wait_until_saved

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_every_tab_and_action_page_opens_offline(
    browser: Browser, live_server: object, settings: Any
) -> None:
    settings.OFFLINE_PREFETCH = True
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    milk = Food.objects.create(
        key="milk",
        name_en="Milk",
        name_fr="Lait",
        measure_type="volume",
        unit="ml",
        default_location="fridge",
        default_shelf_life_days=7,
        default_pack_size=Decimal("1000"),
        aisle="dairy_eggs",
    )
    item = inventory_services.add_stock(
        actor=cook,
        household=household,
        food=milk,
        amount=Decimal(800),
        level=None,
        location="fridge",
        expiry_date=None,
    )
    base = live_server.url
    signed_in = Client()
    signed_in.force_login(cook)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    context.add_cookies(
        [
            {
                "name": settings.SESSION_COOKIE_NAME,
                "value": signed_in.cookies[settings.SESSION_COOKIE_NAME].value,
                "url": base,
            }
        ]
    )
    page = context.new_page()
    home = f"/h/{household.pk}"
    page.goto(f"{base}/households/")
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.goto(f"{base}{home}/stock/")  # the worker now controls the page: one visit saves the rest
    wanted = ["/households/", f"{home}/stock/"] + [
        f"{home}/{name}/" for name in ("recipes", "plan", "groceries", "tools", "more")
    ]
    wanted += [f"{home}/stock/{item.pk}/used/", f"{home}/stock/{item.pk}/discard/"]
    wait_until_saved(page, wanted)

    context.set_offline(True)
    page.reload()
    expect(page.get_by_text("You are offline. Showing the copy saved")).to_be_visible()
    tabs = page.locator("nav.tabs")
    for tab in ("Plan", "Groceries", "More", "Stock"):
        tabs.get_by_role("link", name=tab, exact=True).click()
        expect(tabs.get_by_role("link", name=tab, exact=True)).to_have_attribute(
            "aria-current", "page"
        )
        expect(page.get_by_text("You are offline.")).to_be_visible()
    tabs.get_by_role("link", name="More", exact=True).click()
    page.locator("main").get_by_role("link", name="Recipes").click()  # Recipes live under More
    expect(page.get_by_text("You are offline.")).to_be_visible()
    expect(tabs.get_by_role("link", name="More", exact=True)).to_have_attribute(
        "aria-current", "page"
    )
    page.goto(f"{base}{home}/stock/{item.pk}/used/")
    expect(page.get_by_role("heading", name="Use Milk")).to_be_visible()
    page.goto(f"{base}/")  # the installed app opens here
    expect(page.get_by_role("heading", name="My households")).to_be_visible()
    context.close()
