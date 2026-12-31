"""Browser checks of the first UX round: the commit bar, the menu and the stock card."""

from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from playwright.sync_api import Browser, Page, expect

from catalog.models import Food
from households import services as household_services
from inventory.models import StockItem
from plans.models import PlanEntry
from recipes import services as recipe_services
from recipes.services import IngredientInput, RecipeInput, StepInput

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def kitchen(browser: Browser, live_server: Any, width: int, height: int) -> tuple[Page, Any, str]:
    cook = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    household = household_services.create_household(creator=cook, name="Casa Dupont")
    milk = Food.objects.create(
        key="milk", name_en="Milk", name_fr="Lait", measure_type="volume", unit="ml",
        default_location="fridge", default_shelf_life_days=7,
        default_pack_size=Decimal("1000"), aisle="dairy_eggs",
    )  # fmt: skip
    egg = Food.objects.create(
        key="eggs", name_en="Eggs", name_fr="Oeufs", measure_type="count", unit="piece",
        default_location="fridge", default_shelf_life_days=14,
        default_pack_size=Decimal("6"), aisle="dairy_eggs",
    )  # fmt: skip
    recipe = recipe_services.create_recipe(
        actor=cook,
        household=household,
        data=RecipeInput(
            "Crepes", 4, 10, 20, 3,
            (IngredientInput("Milk", Decimal(500)), IngredientInput("Eggs", Decimal(3))),
            (StepInput("Whisk and fry."),), (),
        ),
    )  # fmt: skip
    PlanEntry.objects.create(
        household=household, kind="cook", recipe=recipe, servings=4, title="Crepes"
    )
    StockItem.objects.create(household=household, food=milk, amount=Decimal(100), location="fridge")
    base = live_server.url
    signed_in = Client()
    signed_in.force_login(cook)
    context = browser.new_context(viewport={"width": width, "height": height})
    context.add_cookies(
        [
            {
                "name": settings.SESSION_COOKIE_NAME,
                "value": signed_in.cookies[settings.SESSION_COOKIE_NAME].value,
                "url": base,
            }
        ]
    )
    del egg
    return context.new_page(), household, base


def test_the_commit_bar_counts_ticks_and_stays_above_the_tab_bar(
    browser: Browser, live_server: Any
) -> None:
    page, household, base = kitchen(browser, live_server, 320, 640)
    page.goto(f"{base}/h/{household.pk}/groceries/")
    status = page.get_by_role("status").filter(has_text="ticked")
    expect(status).to_have_text("0 of 2 ticked")
    page.get_by_role("button", name="Tick all", exact=True).click()
    expect(status).to_have_text("2 of 2 ticked")
    page.get_by_role("button", name="Untick all", exact=True).click()
    expect(status).to_have_text("0 of 2 ticked")
    page.locator('input[name^="buy_"]').first.check()
    expect(status).to_have_text("1 of 2 ticked")

    # The bar is on screen without scrolling, and does not hide behind the tab bar.
    commit = page.get_by_role("button", name="Add ticked items to stock")
    expect(commit).to_be_in_viewport()
    save = commit.bounding_box()
    tabs = page.locator("nav.tabs").bounding_box()
    assert save is not None and tabs is not None
    assert save["y"] + save["height"] <= tabs["y"] + 1
    widths = page.evaluate(
        "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
    )
    assert widths[0] <= widths[1]


def test_the_menu_closes_on_an_outside_tap_and_on_escape(
    browser: Browser, live_server: Any
) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    page.goto(f"{base}/h/{household.pk}/")
    menu = page.locator("details.menu")
    page.locator("details.menu > summary").click()
    assert menu.evaluate("el => el.open")
    page.mouse.click(10, 700)  # empty space below the panel
    assert not menu.evaluate("el => el.open")
    page.locator("details.menu > summary").click()
    page.keyboard.press("Escape")
    assert not menu.evaluate("el => el.open")
    focused = page.evaluate("document.activeElement.tagName")
    assert focused == "SUMMARY"


def test_a_stock_row_shows_its_actions_on_a_tap(browser: Browser, live_server: Any) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    page.goto(f"{base}/h/{household.pk}/stock/")
    expect(page.get_by_role("link", name="Use Milk")).to_be_hidden()
    expect(page.get_by_role("link", name="Throw away")).to_be_hidden()
    page.locator("details.more-actions summary").first.click()
    expect(page.get_by_role("link", name="Throw away")).to_be_visible()
    for name in ("Use Milk", "Move", "Edit", "Throw away"):
        box = page.get_by_role("link", name=name).first.bounding_box()
        assert box is not None and box["height"] >= 43


def test_the_recipe_form_warns_before_losing_changes(browser: Browser, live_server: Any) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    page.goto(f"{base}/h/{household.pk}/recipes/new/")
    ask = (
        "(() => { const e = new Event('beforeunload', { cancelable: true });"
        " window.dispatchEvent(e); return e.defaultPrevented; })()"
    )
    assert page.evaluate(ask) is False  # a clean form leaves without a question
    page.get_by_label("Name").fill("Soup")
    assert page.evaluate(ask) is True  # typed text would be lost
    page.get_by_role("button", name="Save").first.click()  # saving is not leaving
    page.wait_for_url("**/recipes/**")


def test_add_a_food_row_clones_the_last_row_and_saves_it(
    browser: Browser, live_server: Any
) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    page.goto(f"{base}/h/{household.pk}/recipes/new/")
    rows = page.locator("fieldset.recipe-row", has=page.locator('input[name^="ing-"]'))
    before = rows.count()
    page.get_by_role("button", name="Add a food").click()
    assert rows.count() == before + 1
    new = before  # the index of the cloned row
    assert page.locator(f'input[name="ing-{new}-food"]').is_visible()
    page.get_by_label("Name").fill("Milk soup")
    page.locator(f'input[name="ing-{new}-food"]').fill("Milk")
    page.locator(f'input[name="ing-{new}-amount"]').fill("250")
    page.get_by_role("button", name="Save recipe").click()
    page.wait_for_url("**/recipes/**")
    from recipes.models import Recipe

    recipe = Recipe.objects.get(name_en="Milk soup")
    assert recipe.ingredients.count() == 1


def test_a_suggested_amount_is_never_cut_off_on_a_phone(browser: Browser, live_server: Any) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        page.goto(f"{base}/h/{household.pk}/groceries/")
        amount = page.locator('input[name^="amount_"]').first
        for value in ("1000", "10000"):
            amount.fill(value)
            assert amount.evaluate("el => el.scrollWidth <= el.clientWidth"), (width, value)


def test_a_place_chip_keeps_the_focus_when_the_list_is_swapped(
    browser: Browser, live_server: Any
) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    page.goto(f"{base}/h/{household.pk}/stock/")
    chip = page.get_by_role("group", name="Place").get_by_role("button", name="Fridge")
    chip.focus()
    page.keyboard.press("Enter")
    expect(chip).to_have_attribute("aria-pressed", "true")
    expect(chip).to_be_focused()


def test_the_phone_stock_page_links_to_the_recipe_ideas(browser: Browser, live_server: Any) -> None:
    page, household, base = kitchen(browser, live_server, 390, 844)
    PlanEntry.objects.all().delete()  # a planned recipe is not an idea
    StockItem.objects.update(expiry_date=timezone.localdate())
    page.goto(f"{base}/h/{household.pk}/stock/")
    page.get_by_role("link", name="Recipe ideas").click()
    expect(page.get_by_role("link", name="Crepes", exact=True)).to_be_visible()
