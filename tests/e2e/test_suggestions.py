"""Browser test of Use soon: expiring stock, ideas, and the link into the plan form."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from playwright.sync_api import Browser, expect

from catalog.models import Food
from households import services as household_services
from inventory import services as inventory_services
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_use_soon_leads_from_stock_to_a_prefilled_plan_form(
    browser: Browser, live_server: object
) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    milk = Food.objects.create(
        key="milk", name_en="Milk", name_fr="Lait", measure_type="volume", unit="ml",
        default_location="fridge", default_shelf_life_days=7, default_pack_size=Decimal(1000),
    )  # fmt: skip
    inventory_services.add_stock(
        actor=cook, household=household, food=milk, amount=Decimal(800), level=None,
        location="fridge", expiry_date=timezone.localdate() + timedelta(days=2),
    )  # fmt: skip
    recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Custard", 4, 10, 20, 3, (IngredientInput("Milk", Decimal(300)),),
            (StepInput("Heat and stir."),), (),
        ),
    )  # fmt: skip
    base = live_server.url
    signed_in = Client()
    signed_in.force_login(cook)
    context = browser.new_context(viewport={"width": 320, "height": 640})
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
    page.goto(f"{base}/h/{household.pk}/stock/")
    expect(page.get_by_role("heading", name="Use soon")).to_be_visible()
    expect(page.get_by_text("nothing in your plan uses it")).to_be_visible()
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1]

    page.get_by_label("More Milk").click()  # a tap on the row opens its actions
    page.get_by_role("link", name=re.compile(r"^Cook\b")).first.click()
    expect(page.get_by_role("heading", name="Ideas for Milk")).to_be_visible()
    page.get_by_role("link", name="Add to the plan").click()
    assert page.locator('input[name="recipe_name"]').input_value() == "Custard"
