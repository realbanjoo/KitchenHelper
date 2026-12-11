"""Browser test of the recipe journey on a phone-sized screen.

Open a catalog recipe, change the servings, copy it, edit the copy, write a new recipe with Enter
and check that no page forces sideways scrolling at 320 px.
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food, Tool
from households import services as household_services
from recipes.models import Recipe, RecipeIngredient
from tests.helpers import recipe_output

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PASSWORD = "household-cook-passphrase-52"


def assert_no_sideways_scroll(page: Page, label: str) -> None:
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1], f"{label} is wider than the screen: {widths}"


def test_the_recipe_journey_works_in_a_real_browser(browser: Browser, live_server: object) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password=PASSWORD
    )
    household_services.create_household(creator=cook, name="Casa Dupont")
    flour = Food.objects.create(
        key="flour",
        name_en="Wheat flour",
        name_fr="Farine de blé",
        measure_type="weight",
        unit="g",
        default_location="pantry",
        default_shelf_life_days=365,
        default_pack_size=Decimal("1000"),
    )
    Tool.objects.create(key="pan", name_en="Pan", name_fr="Poêle")
    pancakes = Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    RecipeIngredient.objects.create(
        recipe=pancakes, position=1, food=flour, quantity=Decimal("200")
    )

    base = live_server.url
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{base}/accounts/login/")
    page.fill('input[name="username"]', "ana@example.org")
    page.fill('input[name="password"]', PASSWORD)
    page.click('main button[type="submit"]')
    page.get_by_role("link", name="Casa Dupont").click()
    page.locator("nav.tabs").get_by_role("link", name="More", exact=True).click()
    page.locator("main").get_by_role("link", name="Recipes").click()
    page.get_by_role("link", name="Pancakes").click()
    expect(page.get_by_text("200 g")).to_be_visible()
    page.get_by_role("link", name="More servings").click()
    expect(page.get_by_text("250 g")).to_be_visible()

    page.get_by_role("button", name="Copy to my recipes").click()
    expect(page.get_by_role("heading", name="Edit recipe")).to_be_visible()
    page.fill('input[name="name"]', "Sunday pancakes")
    page.press('input[name="name"]', "Enter")  # Enter saves
    expect(page.get_by_role("heading", name="Sunday pancakes")).to_be_visible()

    page.locator(".crumb a").click()
    page.get_by_role("link", name="New recipe").click()
    page.fill('input[name="name"]', "Flour bowl")
    page.fill('input[name="ing-0-food"]', "Wheat flour")
    page.fill('input[name="ing-0-amount"]', "150")
    page.fill('textarea[name="step-0-text"]', "Pour it in a bowl.")
    page.press('input[name="ing-0-amount"]', "Enter")
    expect(page.get_by_role("heading", name="Flour bowl")).to_be_visible()
    expect(page.get_by_text("150 g")).to_be_visible()

    page.set_viewport_size({"width": 320, "height": 640})
    assert_no_sideways_scroll(page, "recipe page")
    page.goto(page.url.rsplit("/", 2)[0] + "/new/")
    expect(page.get_by_role("heading", name="New recipe")).to_be_visible()
    assert_no_sideways_scroll(page, "recipe form")
