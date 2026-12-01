"""Browser test of the plan journey on a phone-sized screen.

Plan a recipe, see what is short, add stock, cook it with the pre-filled form (Enter saves),
then plan a meal prep session and check the prepared portions reach the fridge.
"""

from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, Page, expect

from catalog.models import Ingredient, Tool
from households import services as household_services
from inventory import services as inventory_services
from inventory.models import StockItem, StockKind
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput, ToolInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def no_sideways_scroll(page: Page, label: str) -> None:
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1], f"{label} is wider than the screen: {widths}"


def test_the_plan_journey_works_in_a_real_browser(browser: Browser, live_server: object) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    flour = Ingredient.objects.create(
        key="flour",
        name_en="Wheat flour",
        name_fr="Farine de blé",
        measure_type="weight",
        unit="g",
        default_location="pantry",
        default_shelf_life_days=365,
        default_pack_size=Decimal("1000"),
    )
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
    Tool.objects.create(key="pan", name_en="Pan", name_fr="Poêle")
    recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Pancakes",
            4,
            10,
            20,
            3,
            (IngredientInput("Wheat flour", Decimal(200)), IngredientInput("Milk", Decimal(500))),
            (StepInput("Whisk and fry."),),
            (ToolInput("Pan", True),),
        ),
    )
    inventory_services.add_stock(
        actor=cook,
        household=household,
        ingredient=flour,
        amount=Decimal(800),
        level=None,
        location="pantry",
        expiry_date=None,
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
    expect(page.get_by_role("heading", name="Nothing planned yet")).to_be_visible()

    # Plan a recipe: the plan says what is short and which tool is missing.
    page.get_by_role("link", name="Add to the plan").first.click()
    page.get_by_role("link", name="Cook a recipe").click()
    page.fill('input[name="recipe_name"]', "pancakes")
    page.press('input[name="servings"]', "Enter")  # Enter saves
    expect(page.get_by_text("Short: Milk 500 ml")).to_be_visible()
    expect(page.get_by_text("Missing tool: Pan")).to_be_visible()
    no_sideways_scroll(page, "plan")

    # Buy milk, then cook: the form is pre-filled and Enter saves it.
    inventory_services.add_stock(
        actor=cook,
        household=household,
        ingredient=milk,
        amount=Decimal(1000),
        level=None,
        location="fridge",
        expiry_date=None,
    )
    page.reload()
    expect(page.get_by_text("Covered by your stock")).to_be_visible()
    page.get_by_role("link", name="Cooked").click()
    expect(page.get_by_role("heading", name="Cooked: Pancakes")).to_be_visible()
    expect(page.get_by_text("In stock: 800 g")).to_be_visible()
    no_sideways_scroll(page, "cook form")
    flour_field = page.locator('input[name^="amount_"]').first
    assert flour_field.input_value() == "200"
    flour_field.fill("150")  # the cook edits an amount
    flour_field.press("Enter")
    expect(page.get_by_text("Taken from stock: Wheat flour 150 g, Milk 500 ml.")).to_be_visible()
    expect(page.get_by_text("Recently done")).to_be_visible()
    assert StockItem.objects.get(household=household, ingredient=flour).amount == Decimal(650)
    assert StockItem.objects.get(household=household, ingredient=milk).amount == Decimal(500)

    # A meal prep session stores every portion in the fridge.
    page.get_by_role("link", name="Add to the plan").first.click()
    page.get_by_role("link", name="Meal prep session").click()
    page.fill('input[name="recipe_name"]', "Pancakes")
    page.fill('input[name="servings"]', "6")
    page.click('main button[type="submit"]')
    page.get_by_role("link", name="Cooked").click()
    assert page.locator('input[name="stored_portions_0"]').input_value() == "6"
    page.set_viewport_size({"width": 320, "height": 640})
    no_sideways_scroll(page, "cook form at 320")
    page.get_by_role("button", name="Mark as cooked").click()
    dish = StockItem.objects.get(household=household, kind=StockKind.DISH)
    assert (dish.name, dish.amount, dish.location) == ("Pancakes", Decimal(6), "fridge")

    page.get_by_role("link", name="Stock").click()
    expect(page.get_by_text("from Pancakes")).to_be_visible()
