"""Browser test: pressing Enter in a field does the form's main action, everywhere.

On a phone the keyboard's Go / Search / Done key presses Enter, so every form must treat it as its
primary button (never as a secondary one like "Use all").
"""

import re
from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food, Tool
from households import services as household_services

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PASSWORD = "keyboard-cook-passphrase-52"


def enter(page: Page, selector: str) -> None:
    page.press(selector, "Enter")


def test_enter_triggers_the_main_action_in_every_form(browser: Browser, live_server: Any) -> None:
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
        default_pack_size=Decimal("1000"),
    )
    Tool.objects.create(key="pan", name_en="Pan", name_fr="Poêle")
    page = browser.new_page(viewport={"width": 390, "height": 844})

    # Sign in: Enter in the password field (which has a Show button beside it).
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "ana@example.org")
    page.fill('input[name="password"]', PASSWORD)
    enter(page, 'input[name="password"]')
    expect(page).to_have_url(re.compile(r"/households/$"))

    # Create a household with Enter in its name field.
    page.get_by_role("link", name="New household").click()
    page.fill('input[name="name"]', "Flat 4B")
    enter(page, 'input[name="name"]')
    expect(page.locator(".eyebrow", has_text="Flat 4B")).to_be_visible()
    page.goto(f"{live_server.url}/households/")
    page.get_by_role("link", name="Casa Dupont").click()

    # Search: Enter runs the search.
    page.get_by_role("link", name="Add your first item").click()
    page.fill('input[name="q"]', "flour")
    enter(page, 'input[name="q"]')
    page.get_by_role("link", name="Wheat flour").click()

    # Add: Enter in the amount adds it.
    page.fill('input[name="amount"]', "750")
    enter(page, 'input[name="amount"]')
    expect(page.get_by_text("750 g", exact=True).first).to_be_visible()

    # Use: Enter means "Use" (the typed amount), not "Use all".
    enter(page, '[aria-label="More Wheat flour"]')  # the row opens its actions
    page.get_by_role("link", name="Use Wheat flour").click()
    page.fill('input[name="amount"]', "50")
    enter(page, 'input[name="amount"]')
    expect(page.get_by_text("700 g", exact=True).first).to_be_visible()

    # Edit: Enter in the note saves.
    page.evaluate(
        "document.querySelectorAll('details.more-actions').forEach(d => { d.open = true; })"
    )
    page.get_by_role("link", name="Edit Wheat flour").click()
    page.fill('input[name="note"]', "opened")
    enter(page, 'input[name="note"]')
    expect(page.get_by_text("700 g", exact=True).first).to_be_visible()

    # Move: Enter in "how much to move" moves that part.
    page.evaluate(
        "document.querySelectorAll('details.more-actions').forEach(d => { d.open = true; })"
    )
    page.get_by_role("link", name="Move Wheat flour").click()
    page.select_option('select[name="location"]', "freezer")
    page.fill('input[name="portions"]', "100")
    enter(page, 'input[name="portions"]')
    expect(page.get_by_text("100 g", exact=True).first).to_be_visible()
    expect(page.get_by_text("600 g", exact=True).first).to_be_visible()

    # A custom item: Enter in its name goes on to the add form.
    page.get_by_role("link", name="Add to stock").click()
    page.get_by_role("link", name="Add food that is not in the list").click()
    page.fill('input[name="name"]', "Zaatar")
    enter(page, 'input[name="name"]')
    expect(page.get_by_role("heading", name="Add Zaatar")).to_be_visible()
    page.fill('input[name="amount"]', "80")
    enter(page, 'input[name="amount"]')
    expect(page.locator(".stock-name", has_text="Zaatar")).to_be_visible()

    # A dish: Enter in its name adds it.
    page.get_by_role("link", name="Add to stock").click()
    page.get_by_role("link", name="Add food that is not in the list").click()
    page.fill('input[name="name"]', "Pad thai")
    page.select_option('select[name="measure_type"]', "portions")
    enter(page, 'input[name="name"]')
    expect(page.get_by_role("heading", name="Add Pad thai")).to_be_visible()
    page.fill('input[name="amount"]', "2")
    enter(page, 'input[name="amount"]')
    expect(page.locator(".stock-name", has_text="Pad thai")).to_be_visible()

    # Tools: Enter adds a custom tool.
    page.get_by_role("link", name="More", exact=True).click()
    page.get_by_role("link", name="Tools").click()
    page.fill('input[name="name"]', "Mandoline")
    enter(page, 'input[name="name"]')
    expect(page.get_by_text("Mandoline", exact=True)).to_be_visible()
    page.close()
