"""Browser test of the page shape at phone, tablet and desktop widths, in light and dark.

Set KH_E2E_SHOTS to a folder to also keep a screenshot of every page and size.
"""

import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from playwright.sync_api import Browser, Page

from catalog.models import Food, Tool
from households import services as household_services
from inventory.models import StockItem
from plans.models import PlanEntry
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput, ToolInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PASSWORD = "household-cook-passphrase-52"
SIZES = {
    "320": (320, 640),
    "360": (360, 740),
    "390": (390, 844),
    "414": (414, 896),
    "768": (768, 1024),
    "1023": (1023, 800),
    "1024": (1024, 800),
    "1280": (1280, 800),
    "1440": (1440, 900),
    "1920": (1920, 1080),
}
SHOTS = os.environ.get("KH_E2E_SHOTS")
TABS_THAT_OVERFLOW = (
    "[...document.querySelectorAll('.tab')]"
    ".filter(t => t.scrollWidth > t.clientWidth).map(t => t.textContent)"
)
LISTS_THAT_OVERFLOW = (  # a list wider than its box would run into the column next to it
    "[...document.querySelectorAll('.table-scroll')]"
    ".filter(t => t.scrollWidth > t.clientWidth + 1).length"
)


def no_sideways_scroll(page: Page) -> list[int]:
    return page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )


def test_every_page_fits_and_the_tabs_move_with_the_screen_size(
    browser: Browser, live_server: object
) -> None:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password=PASSWORD
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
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
    Food.objects.create(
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
    Tool.objects.create(key="whisk", name_en="Whisk", name_fr="Fouet")
    StockItem.objects.create(
        household=household,
        food=flour,
        amount=Decimal(800),
        location="pantry",
    )
    eggs = Food.objects.create(
        key="eggs", name_en="Eggs", name_fr="Oeufs", measure_type="count", unit="item",
        default_location="fridge", default_shelf_life_days=14, default_pack_size=Decimal(6),
    )  # fmt: skip
    StockItem.objects.create(  # expiring tomorrow: the Use soon card shows on Stock and Plan
        household=household,
        food=eggs,
        amount=Decimal(6),
        location="fridge",
        expiry_date=timezone.localdate() + timedelta(days=1),
    )
    recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Omelette with a long enough name to wrap on a phone", 2, 5, 5, 1,
            (IngredientInput("Eggs", Decimal(3)),), (StepInput("Beat and fry."),), (),
        ),
    )  # fmt: skip
    recipe = recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Sunday pancakes with a rather long name to test wrapping",
            4,
            10,
            20,
            2,
            (
                IngredientInput("Wheat flour", Decimal(250)),
                IngredientInput("Milk", Decimal(500), Decimal(2), "cups", "whole"),
            ),
            (StepInput("Whisk everything together until smooth."), StepInput("Cook in a hot pan.")),
            (ToolInput("Pan", True), ToolInput("Whisk", False)),
        ),
    )
    cooking = PlanEntry.objects.create(
        household=household,
        kind="cook",
        recipe=recipe,
        servings=8,
        title="Sunday pancakes with a rather long name to test wrapping",
    )
    base = live_server.url
    signed_in = Client()
    signed_in.force_login(cook)  # one session for every size: sign-in attempts are rate limited
    session = signed_in.cookies[settings.SESSION_COOKIE_NAME].value
    hid = str(household.pk)
    pages = {
        "stock": f"/h/{hid}/stock/",
        "recipes": f"/h/{hid}/recipes/",
        "plan": f"/h/{hid}/plan/",
        "plan-add": f"/h/{hid}/plan/add/?kind=cook",
        "cook": f"/h/{hid}/plan/{cooking.pk}/cook/",
        "recipe": f"/h/{hid}/recipes/{recipe.pk}/",
        "recipe-form": f"/h/{hid}/recipes/{recipe.pk}/edit/",
        "history": f"/h/{hid}/stock/history/",
        "groceries": f"/h/{hid}/groceries/",
        "groceries-recipe": f"/h/{hid}/groceries/?group=recipe",
        "more": f"/h/{hid}/more/",
        "tools": f"/h/{hid}/tools/",
        "members": f"/h/{hid}/",
    }
    # The phone's setting, the language, and the theme chosen in the menu (if any).
    for scheme, language, chosen in (
        ("light", "en", ""),
        ("dark", "fr", ""),
        ("dark", "en", "light"),
        ("light", "fr", "dark"),
    ):
        for size, (width, height) in SIZES.items():
            context = browser.new_context(
                viewport={"width": width, "height": height}, color_scheme=scheme
            )
            context.add_cookies(
                [
                    {"name": settings.SESSION_COOKIE_NAME, "value": session, "url": base},
                    {"name": settings.LANGUAGE_COOKIE_NAME, "value": language, "url": base},
                    *([{"name": "kh_theme", "value": chosen, "url": base}] if chosen else []),
                ]
            )
            page = context.new_page()
            content_left = set()
            for name, path in pages.items():
                page.goto(base + path)
                widths = no_sideways_scroll(page)
                assert widths[0] <= widths[1], f"{name} at {size} {scheme}: {widths}"
                tabs = page.locator("nav.tabs").bounding_box()
                main = page.locator("main").bounding_box()
                assert tabs is not None and main is not None
                if width >= 1024:  # desktop: a side menu to the left of the content
                    assert tabs["x"] + tabs["width"] <= main["x"] + 1, (name, size)
                elif width >= 768:  # tablet: a row above the content
                    assert tabs["y"] + tabs["height"] <= main["y"] + 1, (name, size)
                else:  # phone: a bar fixed to the bottom edge
                    assert tabs["y"] + tabs["height"] >= height - 1, (name, size)
                content_left.add(round(main["x"]))
                assert page.evaluate(LISTS_THAT_OVERFLOW) == 0, f"{name} at {size} {language}"
                clipped = page.evaluate(TABS_THAT_OVERFLOW)
                assert clipped == [], f"tab text does not fit at {size}: {clipped}"
                if SHOTS:
                    Path(SHOTS).mkdir(parents=True, exist_ok=True)
                    page.screenshot(
                        path=f"{SHOTS}/{name}-{size}-{chosen or scheme}-{language}.png",
                        full_page=True,
                    )
            assert len(content_left) == 1, f"the content column moves between pages: {content_left}"
            context.close()
