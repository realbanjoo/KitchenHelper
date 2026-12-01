"""Browser test of the grocery journey on a phone-sized screen.

Plan a recipe, read the list, record the shopping with Enter, see it in the stock and the list empty.
"""

from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, expect

from catalog.models import Ingredient
from households import services as household_services
from inventory.models import StockItem
from plans.models import PlanEntry
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_the_grocery_journey_works_in_a_real_browser(browser: Browser, live_server: object) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    milk = Ingredient.objects.create(
        key="milk",
        name_en="Milk",
        name_fr="Lait",
        measure_type="volume",
        unit="ml",
        default_location="fridge",
        default_shelf_life_days=7,
        default_pack_size=Decimal("1000"),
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
    base = live_server.url  # type: ignore[attr-defined]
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
    expect(page.get_by_text("500 ml")).to_be_visible()  # the shortage; the pack is suggested on the next page

    page.get_by_role("link", name="I went shopping").click()
    expect(page.get_by_role("heading", name="Record shopping")).to_be_visible()
    amount = page.locator('input[name^="amount_"]').first
    assert amount.input_value() == "1000"
    amount.press("Enter")  # the suggestion is right: Enter saves it
    expect(page.get_by_text("Added to your stock: Milk 1 l.")).to_be_visible()
    expect(page.get_by_text("Nothing to buy")).to_be_visible()
    assert StockItem.objects.get(household=household, ingredient=milk).amount == Decimal(1000)

    page.locator("nav.tabs").get_by_role("link", name="Plan", exact=True).click()
    expect(page.get_by_text("Covered by your stock")).to_be_visible()
