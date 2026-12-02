"""Browser test of the food plan: buy a food, and cooked food a planned meal prep will make.

Plan a bowl that needs cooked rice and a rice batch (meal prep): the bowl is not short. Plan buying
flour and see it on the grocery list. Cook the batch, see the rice in stock, then cook the bowl.
"""

from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food
from households import services as household_services
from inventory import services as inventory_services
from inventory.models import StockItem
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def no_sideways_scroll(page: Page, label: str) -> None:
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1], f"{label} is wider than the screen: {widths}"


def test_planned_rice_feeds_the_bowl_and_buying_reaches_the_list(
    browser: Browser, live_server: object
) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    flour = Food.objects.create(
        key="flour", name_en="Wheat flour", name_fr="Farine de blé", measure_type="weight",
        unit="g", default_location="pantry", default_shelf_life_days=365,
    )  # fmt: skip
    rice = Food.objects.create(
        key="cooked_rice", name_en="Cooked rice", name_fr="Riz cuit", measure_type="weight",
        unit="g", default_location="fridge", default_shelf_life_days=3,
    )  # fmt: skip
    recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Rice batch", 4, None, None, None, (IngredientInput("Wheat flour", Decimal(100)),),
            (), (), output_food="Cooked rice", output_amount=Decimal(600),
        ),
    )  # fmt: skip
    recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Rice bowl", 1, None, None, None, (IngredientInput("Cooked rice", Decimal(150)),),
            (), (),
        ),
    )  # fmt: skip
    inventory_services.add_stock(
        actor=cook, household=household, food=flour, amount=Decimal(500), level=None,
        location="pantry", expiry_date=None,
    )  # fmt: skip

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
    plan = f"{base}/h/{household.pk}/plan/"

    # The bowl comes first and is short of rice, until a rice batch is planned.
    page.goto(f"{plan}add/?kind=cook")
    page.fill('input[name="recipe_name"]', "Rice bowl")
    page.fill('input[name="servings"]', "1")
    page.press('input[name="servings"]', "Enter")
    expect(page.get_by_text("Short: Cooked rice 150 g")).to_be_visible()
    page.goto(f"{plan}add/?kind=prep")
    page.fill('input[name="recipe_name"]', "Rice batch")
    page.press('input[name="servings"]', "Enter")
    expect(page.get_by_text("Cooked rice: 150 g from your plan (Rice batch)")).to_be_visible()
    expect(page.get_by_text("Short:")).to_have_count(0)
    no_sideways_scroll(page, "plan")

    # Plan buying more flour: it joins the grocery list.
    page.goto(f"{plan}add/?kind=buy")
    page.fill('input[name="food_name"]', "wheat flour")
    page.fill('input[name="quantity"]', "750")
    page.press('input[name="quantity"]', "Enter")
    expect(page.get_by_text("750 g")).to_be_visible()
    page.set_viewport_size({"width": 320, "height": 640})
    no_sideways_scroll(page, "plan with a purchase")
    page.goto(f"{base}/h/{household.pk}/groceries/")
    expect(page.get_by_text("Wheat flour").first).to_be_visible()
    expect(page.get_by_text("750 g needed")).to_be_visible()
    no_sideways_scroll(page, "grocery list")

    # Cook the batch (meal prep keeps all of it), then the bowl takes rice from stock.
    page.goto(plan)
    page.get_by_role("link", name="Cooked Rice batch").click()
    assert page.locator('input[name="stored_amount_0"]').input_value() == "600"
    page.get_by_role("button", name="Mark as cooked").click()
    stored = StockItem.objects.get(household=household, food=rice)
    assert (stored.amount, stored.location) == (Decimal(600), "fridge")
    page.goto(plan)
    page.get_by_role("link", name="Cooked Rice bowl").click()
    expect(page.get_by_text("In stock: 600 g")).to_be_visible()
    page.get_by_role("button", name="Mark as cooked").click()
    assert StockItem.objects.get(household=household, food=rice).amount == Decimal(450)
