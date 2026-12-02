"""Browser test: the grocery list opens and keeps ticks without a connection."""

from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, expect

from catalog.models import Food
from households import services as household_services
from plans.models import PlanEntry
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_the_list_opens_offline_and_keeps_ticks(browser: Browser, live_server: object) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    Food.objects.create(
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
            "Crepes", 4, 10, 20, 3, (IngredientInput("Milk", Decimal(500)),),
            (StepInput("Whisk and fry."),), (),
        ),
    )  # fmt: skip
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
    url = f"{base}/h/{household.pk}/groceries/"
    page.goto(url)
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.reload()  # now controlled by the worker, which saves this page
    expect(page.get_by_role("heading", name="Groceries")).to_be_visible()
    page.wait_for_function("caches.open('kh-pages-v1').then(c => c.keys()).then(k => k.length > 1)")

    context.set_offline(True)
    page.reload()
    expect(page.get_by_text("You are offline. Showing the last saved copy.")).to_be_visible()
    save = page.get_by_role("button", name="Add ticked items to stock")
    expect(save).to_be_disabled()
    page.locator('input[name^="buy_"]').first.check()
    page.reload()
    assert page.locator('input[name^="buy_"]').first.is_checked()

    context.set_offline(False)
    page.reload()
    expect(save).to_be_enabled()
    assert page.locator('input[name^="buy_"]').first.is_checked()
    page.locator('input[name^="buy_"]').first.press("Enter")
    expect(page.get_by_text("Added to your stock: Milk")).to_be_visible()

    # Signing out forgets the saved pages.
    page.locator("summary").first.click()
    page.get_by_role("button", name="Sign out").click()
    page.wait_for_url("**/accounts/login/**")
    kept = page.evaluate(
        "caches.open('kh-pages-v1').then(c => c.keys())"
        ".then(k => k.map(r => new URL(r.url).pathname))"
    )
    assert kept == ["/offline/"]
    context.close()
