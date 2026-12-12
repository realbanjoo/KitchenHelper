"""Browser test of the grocery journey on a phone-sized screen.

Plan a recipe, read the list, record the shopping with Enter, see the stock and an empty list.
"""

from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food
from households import services as household_services
from inventory.models import StockItem
from plans.models import PlanEntry
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def group_by(page: Page, label: str) -> None:
    """Pick a grouping in the filter sheet and apply it (the page reloads, ticks are not kept)."""
    page.get_by_role("button", name="Filters").click()
    page.get_by_label(label, exact=True).check()
    page.get_by_role("button", name="Show").click()


def test_the_grocery_journey_works_in_a_real_browser(browser: Browser, live_server: object) -> None:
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
    recipe = recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Crepes",
            4,
            10,
            20,
            3,
            (IngredientInput("Milk", Decimal(500)),),
            (StepInput("Whisk and fry."),),
            (),
        ),
    )
    PlanEntry.objects.create(
        household=household, kind="cook", recipe=recipe, servings=4, title="Crepes"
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
    page.goto(f"{base}/h/{household.pk}/plan/")
    page.get_by_role("link", name="See what to buy").click()
    expect(page.get_by_role("heading", name="Groceries")).to_be_visible()
    expect(page.get_by_text("500 ml needed")).to_be_visible()  # the shortage, on the row itself
    amount = page.locator('input[name^="amount_"]').first
    assert amount.input_value() == "1000"  # the suggested pack, editable on the spot
    expect(page.get_by_role("button", name="Add ticked items to stock")).to_be_visible()

    # Group by recipe and back; both fit at 320 px.
    group_by(page, "Recipe")
    expect(page.get_by_role("heading", name="Crepes", level=3)).to_be_visible()
    page.set_viewport_size({"width": 320, "height": 640})
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1]
    page.set_viewport_size({"width": 390, "height": 844})
    group_by(page, "Aisle")
    expect(page.get_by_role("heading", name="Dairy and eggs", level=3)).to_be_visible()

    # Nothing is ticked yet: "Tick all" ticks the row, the details change where it goes.
    page.get_by_role("button", name="Tick all", exact=True).click()
    assert page.locator('input[name^="buy_"]').first.is_checked()
    page.get_by_text("Fridge · expires").click()  # open the details
    page.locator('select[name^="place_"]').select_option("pantry")
    amount.press("Enter")  # Enter saves the form
    expect(page.get_by_text("Added to your stock: Milk 1 l.")).to_be_visible()
    expect(page.get_by_text("Nothing to buy")).to_be_visible()
    lot = StockItem.objects.get(household=household, food=milk)
    assert (lot.amount, lot.location) == (Decimal(1000), "pantry")

    page.locator("nav.tabs").get_by_role("link", name="Plan", exact=True).click()
    expect(page.get_by_text("Covered by your stock")).to_be_visible()
