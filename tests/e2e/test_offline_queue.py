"""Browser tests: quick actions made without signal are kept, then sent once when it is back."""

from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from playwright.sync_api import Browser, BrowserContext, Page, expect

from catalog.models import Food
from households import services as household_services
from inventory import services as inventory_services
from inventory.models import StockItem
from tests.e2e.saved_pages import wait_until_saved

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


class Kitchen:
    """A signed-in browser on a household with 800 ml of milk, the worker running."""

    def __init__(self, browser: Browser, live_server: Any) -> None:
        self.cook = get_user_model().objects.create_user(
            email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
        )
        self.household = household_services.create_household(creator=self.cook, name="Casa")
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
        self.item = inventory_services.add_stock(
            actor=self.cook,
            household=self.household,
            food=milk,
            amount=Decimal(800),
            level=None,
            location="fridge",
            expiry_date=None,
        )
        self.base = live_server.url
        self.home = f"/h/{self.household.pk}"
        signed_in = Client()
        signed_in.force_login(self.cook)
        self.context: BrowserContext = browser.new_context(viewport={"width": 390, "height": 844})
        self.context.add_cookies(
            [
                {
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": signed_in.cookies[settings.SESSION_COOKIE_NAME].value,
                    "url": self.base,
                }
            ]
        )
        self.page: Page = self.context.new_page()

    def save_pages_then_go_offline(self, *action_pages: str) -> None:
        page = self.page
        page.goto(f"{self.base}{self.home}/stock/")
        page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        paths = [f"{self.home}/stock/", *action_pages]
        for path in paths:
            page.goto(f"{self.base}{path}")
        wait_until_saved(page, [path.split("?")[0] for path in paths])
        page.goto(f"{self.base}{self.home}/stock/")
        self.context.set_offline(True)

    def amount(self) -> Decimal:
        return StockItem.objects.get(pk=self.item.pk).amount or Decimal(0)


def test_using_stock_without_signal_is_sent_once_when_back_online(
    browser: Browser, live_server: Any
) -> None:
    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    used = f"{kitchen.home}/stock/{kitchen.item.pk}/used/"
    kitchen.save_pages_then_go_offline(used)

    page.goto(f"{kitchen.base}{used}")
    page.locator('input[name="amount"]').fill("200")
    page.get_by_role("button", name="Use", exact=True).click()
    expect(page.get_by_text("Saved on your phone.")).to_be_visible()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()
    expect(page.get_by_text("Waiting to be sent").first).to_be_visible()
    assert kitchen.amount() == Decimal(800)  # nothing reached the server yet
    assert "kh_occurred_at=17" in page.evaluate("khQueue.all().then(q => q[0].body)")

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.wait_for_timeout(500)
    assert kitchen.amount() == Decimal(600)  # applied once
    page.reload()
    expect(page.get_by_text("change waiting")).to_have_count(0)
    kitchen.context.close()


def test_a_change_that_no_longer_applies_is_reported_not_lost(
    browser: Browser, live_server: Any
) -> None:
    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    discard = f"{kitchen.home}/stock/{kitchen.item.pk}/discard/"
    kitchen.save_pages_then_go_offline(discard)

    page.goto(f"{kitchen.base}{discard}")
    page.get_by_role("button", name="Throw away").click()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()
    StockItem.objects.filter(pk=kitchen.item.pk).delete()  # someone else removed it meanwhile

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.goto(f"{kitchen.base}/sync/")
    expect(page.get_by_text("This item no longer exists.")).to_be_visible()
    page.get_by_role("button", name="Dismiss").click()
    expect(page.get_by_text("Nothing is waiting.")).to_be_visible()
    kitchen.context.close()


def test_signing_out_offline_is_refused_and_keeps_the_changes(
    browser: Browser, live_server: Any
) -> None:
    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    used = f"{kitchen.home}/stock/{kitchen.item.pk}/used/"
    kitchen.save_pages_then_go_offline(used)
    page.goto(f"{kitchen.base}{used}")
    page.locator('input[name="amount"]').fill("100")
    page.get_by_role("button", name="Use", exact=True).click()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()

    asked: list[str] = []

    def answer(dialog: Any, accept: bool) -> None:
        asked.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.once("dialog", lambda dialog: answer(dialog, False))
    page.locator("summary").first.click()
    page.get_by_role("button", name="Sign out").click()
    assert asked and "back online" in asked[0]  # signing out needs the server
    assert page.evaluate("khQueue.all().then(q => q.length)") == 1  # nothing was wiped
    kitchen.context.close()


def test_adding_stock_offline_from_the_saved_foods_is_sent_once(
    browser: Browser, live_server: Any
) -> None:
    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    add = f"{kitchen.home}/stock/add/"
    kitchen.save_pages_then_go_offline(add, f"{kitchen.home}/foods.json")

    page.goto(f"{kitchen.base}{add}")
    page.locator('input[name="q"]').fill("lait")  # the French name finds the milk
    page.get_by_role("button", name="Milk").click()
    page.locator('[data-add-form] input[name="amount"]').fill("500")
    page.locator("[data-add-form]").get_by_role("button", name="Add to stock").click()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()
    expect(page.locator(".overlay-card").get_by_text("Not sent yet")).to_be_visible()

    page.goto(f"{kitchen.base}{add}")
    page.locator('input[name="q"]').fill("grandma jam")
    expect(page.get_by_text("You are offline, so the catalog cannot be searched.")).to_be_visible()
    page.get_by_role("button", name="Add as my own food").click()
    page.locator('[data-add-form] select[name="measure_type"]').select_option("weight")
    page.locator('[data-add-form] input[name="amount"]').fill("300")
    page.locator("[data-add-form]").get_by_role("button", name="Add to stock").click()
    expect(page.get_by_text("2 changes waiting to be sent")).to_be_visible()
    assert StockItem.objects.count() == 1

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.wait_for_timeout(500)
    assert StockItem.objects.count() == 3  # the milk, 500 ml more milk, the jam: each once
    assert Food.objects.filter(name_en__iexact="Grandma jam").count() == 1
    kitchen.context.close()


def test_planning_and_editing_stock_offline_are_each_sent_once(
    browser: Browser, live_server: Any
) -> None:
    from plans.models import PlanEntry
    from recipes.models import Recipe
    from tests.helpers import recipe_output

    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    Recipe.objects.create(household=kitchen.household, name_en="Pancakes", **recipe_output())
    plan_add = f"{kitchen.home}/plan/add/"
    edit = f"{kitchen.home}/stock/{kitchen.item.pk}/edit/"
    kitchen.save_pages_then_go_offline(f"{kitchen.home}/plan/", f"{plan_add}?kind=cook", edit)

    page.goto(f"{kitchen.base}{plan_add}?kind=cook")
    page.locator('input[name="recipe_name"]').fill("pancakes")
    page.get_by_role("button", name="Add to the plan").click()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()

    page.goto(f"{kitchen.base}{edit}")
    page.locator('input[name="amount"]').fill("700")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("2 changes waiting to be sent")).to_be_visible()
    assert PlanEntry.objects.count() == 0 and kitchen.amount() == Decimal(800)

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.wait_for_timeout(500)
    assert PlanEntry.objects.filter(household=kitchen.household).count() == 1
    assert kitchen.amount() == Decimal(700)
    kitchen.context.close()


def test_a_recipe_written_offline_shows_as_not_sent_and_is_sent_once(
    browser: Browser, live_server: Any
) -> None:
    from recipes.models import Recipe

    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    new = f"{kitchen.home}/recipes/new/"
    kitchen.save_pages_then_go_offline(f"{kitchen.home}/recipes/", new)

    page.goto(f"{kitchen.base}{new}")
    page.locator('input[name="name"]').fill("Milk rice")
    page.locator('input[name="ing-0-food"]').fill("Milk")
    page.locator('input[name="ing-0-amount"]').fill("500")
    assert page.get_by_role("button", name="Save and add rows").is_disabled()
    page.get_by_role("button", name="Save recipe").click()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()
    expect(page.locator(".overlay-card").get_by_text("New recipe: Milk rice")).to_be_visible()
    assert not Recipe.objects.filter(name_en="Milk rice").exists()

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.wait_for_timeout(500)
    assert Recipe.objects.filter(name_en="Milk rice").count() == 1
    kitchen.context.close()


def test_a_food_a_recipe_and_a_plan_item_made_offline_are_sent_in_order(
    browser: Browser, live_server: Any
) -> None:
    from plans.models import PlanEntry
    from recipes.models import Recipe, RecipeIngredient

    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    home = kitchen.home
    food_new, recipe_new = f"{home}/stock/food/new/", f"{home}/recipes/new/"
    plan_add = f"{home}/plan/add/"
    kitchen.save_pages_then_go_offline(
        f"{home}/plan/", f"{home}/recipes/", food_new, recipe_new, f"{plan_add}?kind=cook"
    )

    page.goto(f"{kitchen.base}{food_new}")
    page.locator('input[name="name"]').fill("Saffron mix")
    page.locator('select[name="measure_type"]').select_option("weight")
    page.get_by_role("button", name="Create and add to stock").click()
    page.goto(f"{kitchen.base}{recipe_new}")
    page.locator('input[name="name"]').fill("Saffron rice")
    page.locator('input[name="ing-0-food"]').fill("Saffron mix")
    page.locator('input[name="ing-0-amount"]').fill("5")
    page.get_by_role("button", name="Save recipe").click()
    page.goto(f"{kitchen.base}{plan_add}?kind=cook")
    page.locator('input[name="recipe_name"]').fill("Saffron rice")
    page.get_by_role("button", name="Add to the plan").click()
    expect(page.get_by_text("3 changes waiting to be sent")).to_be_visible()

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.wait_for_timeout(500)
    recipe = Recipe.objects.get(name_en="Saffron rice")
    assert RecipeIngredient.objects.filter(recipe=recipe, food__name_en="Saffron mix").count() == 1
    assert PlanEntry.objects.filter(household=kitchen.household, recipe=recipe).count() == 1
    kitchen.context.close()


def test_a_tool_added_offline_shows_as_not_sent_and_is_sent_once(
    browser: Browser, live_server: Any
) -> None:
    from inventory.models import OwnedTool

    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    tools = f"{kitchen.home}/tools/"
    kitchen.save_pages_then_go_offline(tools)

    page.goto(f"{kitchen.base}{tools}")
    page.locator('form[data-label-from] input[name="name"]').fill("Whisk")
    page.get_by_role("button", name="Add tool").click()
    expect(page.locator(".overlay-card").get_by_text("New tool: Whisk")).to_be_visible()

    kitchen.context.set_offline(False)
    page.wait_for_function("window.khPending === 0")
    page.wait_for_timeout(500)
    assert OwnedTool.objects.filter(household=kitchen.household, tool__name_en="Whisk").count() == 1
    kitchen.context.close()


def test_a_step_waiting_to_be_sent_shows_on_a_closed_phone_row(
    browser: Browser, live_server: Any
) -> None:
    kitchen = Kitchen(browser, live_server)
    page = kitchen.page
    kitchen.save_pages_then_go_offline()
    page.get_by_label("More Milk").click()
    page.get_by_role("button", name="Add more: Milk").click()
    expect(page.get_by_text("1 change waiting to be sent")).to_be_visible()
    expect(page.locator(".row-menu[open]")).to_have_count(0)
    marks = page.locator(".stock-tr .waiting-badge:visible")
    expect(marks).to_have_count(1)  # − and + wait together, but one mark is enough
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        sizes = page.evaluate(
            "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
        )
        assert sizes[0] <= sizes[1], width
        name = page.locator(".stock-tr .cell-name").bounding_box()
        mark = marks.bounding_box()
        assert name is not None and mark is not None
        assert name["width"] > 40 and mark["x"] + mark["width"] <= width
    kitchen.context.close()
