"""Browser checks of the theme choice: it beats the phone setting, sticks, and works offline."""

from typing import Any

import pytest
from playwright.sync_api import Browser, Locator, Page, expect

from tests.e2e.test_ux_quick_wins import kitchen

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

MENU_BUTTON = "details.menu > summary"
THEME_SUMMARY = "details.submenu:has(.theme-form) > summary"
LANGUAGE_SUMMARY = "details.submenu:has(.lang-form) > summary"
PAPER_LIGHT = "rgb(251, 246, 236)"  # --paper, light
PAPER_DARK = "rgb(22, 18, 14)"  # --paper, dark


def open_login(browser: Browser, live_server: Any, scheme: str) -> Page:
    context = browser.new_context(viewport={"width": 390, "height": 800}, color_scheme=scheme)
    page = context.new_page()
    page.goto(live_server.url + "/accounts/login/")
    return page


def paper(page: Page) -> str:
    return page.evaluate("getComputedStyle(document.body).backgroundColor")


def theme_button(page: Page, name: str) -> Locator:
    """By value: the current item's accessible name also holds the check mark."""
    return page.locator(f'button[name="theme"][value="{name.lower()}"]')


def open_submenu(page: Page, summary: str) -> None:
    if not page.locator("details.menu").evaluate("menu => menu.open"):
        page.locator(MENU_BUTTON).click()
    if not page.locator(summary).locator("..").evaluate("details => details.open"):
        page.locator(summary).click()


def choose(page: Page, name: str) -> None:
    open_submenu(page, THEME_SUMMARY)
    theme_button(page, name).click()


def test_light_beats_a_dark_phone_and_is_remembered(browser: Browser, live_server: Any) -> None:
    page = open_login(browser, live_server, "dark")
    assert paper(page) == PAPER_DARK
    choose(page, "Light")
    assert paper(page) == PAPER_LIGHT
    assert page.locator("details.menu").evaluate("m => m.open")  # the menu stays open
    page.reload()
    assert paper(page) == PAPER_LIGHT
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    open_submenu(page, THEME_SUMMARY)
    expect(theme_button(page, "Light")).to_have_attribute("aria-pressed", "true")


def test_dark_beats_a_light_phone_and_system_goes_back(browser: Browser, live_server: Any) -> None:
    page = open_login(browser, live_server, "light")
    choose(page, "Dark")
    assert paper(page) == PAPER_DARK
    expect(page.locator("[data-theme-status]")).to_have_text("Theme: Dark")
    assert theme_button(page, "Dark").inner_text().strip() == "Dark"
    bar = page.locator('meta[name="theme-color"]').first
    assert bar.get_attribute("content") == "#16120e"
    choose(page, "System")
    assert paper(page) == PAPER_LIGHT
    assert page.evaluate("document.documentElement.hasAttribute('data-theme')") is False
    assert all(cookie["name"] != "kh_theme" for cookie in page.context.cookies())


def test_the_choice_works_offline_and_from_the_keyboard(browser: Browser, live_server: Any) -> None:
    page = open_login(browser, live_server, "light")
    page.context.set_offline(True)
    page.locator(MENU_BUTTON).focus()
    page.keyboard.press("Enter")
    page.locator(THEME_SUMMARY).focus()
    page.keyboard.press("Enter")
    theme_button(page, "Dark").focus()
    page.keyboard.press("Enter")
    assert paper(page) == PAPER_DARK
    page.keyboard.press("Escape")  # the submenu closes first and keeps the focus
    assert not page.locator("details.submenu:has(.theme-form)").evaluate("m => m.open")
    assert page.locator("details.menu").evaluate("m => m.open")
    assert page.evaluate("document.activeElement.textContent.includes('Theme')")
    page.keyboard.press("Escape")  # then the menu
    assert not page.locator("details.menu").evaluate("m => m.open")


def test_a_saved_page_with_an_old_theme_follows_the_cookie(
    browser: Browser, live_server: Any
) -> None:
    page = open_login(browser, live_server, "light")
    page.context.add_cookies([{"name": "kh_theme", "value": "dark", "url": live_server.url}])
    page.route("**/accounts/login/", lambda route: route.fulfill(
        status=200, content_type="text/html",
        body=route.fetch().text().replace("<html ", '<html data-theme="light" ', 1),
    ))  # fmt: skip
    page.reload()
    assert paper(page) == PAPER_DARK


@pytest.mark.parametrize("size", [(320, 568), (568, 320)], ids=["small-phone", "landscape"])
def test_the_open_menu_fits_the_screen_or_scrolls(
    browser: Browser, live_server: Any, size: tuple[int, int]
) -> None:
    page, _household, base = kitchen(browser, live_server, *size)
    page.goto(base + "/households/")
    page.locator(MENU_BUTTON).click()
    page.locator(THEME_SUMMARY).click()
    panel = page.locator(".menu-panel")
    box = panel.bounding_box()
    assert box is not None
    reachable = box["y"] + box["height"] <= size[1] + 1 or panel.evaluate(
        "p => p.scrollHeight > p.clientHeight && getComputedStyle(p).overflowY !== 'visible'"
    )
    assert reachable, f"the last menu item is cut off at {size}: {box}"


def test_with_cookies_blocked_the_page_loads_and_the_choice_lasts_for_the_page(
    browser: Browser, live_server: Any
) -> None:
    context = browser.new_context(viewport={"width": 390, "height": 800}, color_scheme="light")
    context.add_init_script(
        "Object.defineProperty(document, 'cookie', {get() { throw new Error('blocked'); },"
        " set(v) { throw new Error('blocked'); }});"
    )
    page = context.new_page()
    page.goto(live_server.url + "/accounts/login/")
    assert paper(page) == PAPER_LIGHT
    choose(page, "Dark")
    assert paper(page) == PAPER_DARK


def test_without_javascript_the_menu_form_sets_the_theme(
    browser: Browser, live_server: Any
) -> None:
    context = browser.new_context(
        viewport={"width": 390, "height": 800}, color_scheme="light", java_script_enabled=False
    )
    page = context.new_page()
    page.goto(live_server.url + "/accounts/login/")
    page.locator(MENU_BUTTON).click()
    page.locator(THEME_SUMMARY).click()
    theme_button(page, "Dark").click()  # a real form post, then back to the same page
    page.wait_for_load_state()
    assert page.get_attribute("html", "data-theme") == "dark"
    assert paper(page) == PAPER_DARK


def test_opening_one_submenu_closes_the_other_and_a_language_choice_reloads(
    browser: Browser, live_server: Any
) -> None:
    page = open_login(browser, live_server, "light")
    open_submenu(page, THEME_SUMMARY)
    page.locator(LANGUAGE_SUMMARY).click()
    assert page.locator(f"{LANGUAGE_SUMMARY} >> xpath=..").evaluate("d => d.open")
    expect(page.locator("details.submenu:has(.theme-form)")).not_to_have_attribute("open", "")
    page.get_by_role("button", name="Français").click()
    expect(page.locator("html")).to_have_attribute("lang", "fr")
    assert not page.locator("details.menu").evaluate("m => m.open")


def test_the_submenus_have_their_own_icons_hidden_from_screen_readers(
    browser: Browser, live_server: Any
) -> None:
    page = open_login(browser, live_server, "light")
    page.locator(MENU_BUTTON).click()
    for summary in (LANGUAGE_SUMMARY, THEME_SUMMARY):
        icon = page.locator(f"{summary} svg")
        assert icon.count() == 1 and icon.get_attribute("aria-hidden") == "true"
    names = {
        page.locator(summary).inner_text().strip() for summary in (LANGUAGE_SUMMARY, THEME_SUMMARY)
    }
    assert names == {"Language", "Theme"}


def test_tabbing_out_closes_the_menu_and_escape_follows_the_focus(
    browser: Browser, live_server: Any
) -> None:
    page = open_login(browser, live_server, "light")
    open_submenu(page, THEME_SUMMARY)
    page.locator(LANGUAGE_SUMMARY).focus()  # focus is on another row than the open choice list
    page.keyboard.press("Escape")
    assert not page.locator("details.menu").evaluate("m => m.open")  # the whole menu closes
    page.locator(MENU_BUTTON).click()
    page.locator(THEME_SUMMARY).click()  # collapse its list: the Theme row is now the last stop
    page.locator(THEME_SUMMARY).focus()
    page.keyboard.press("Tab")  # on into the page
    assert not page.locator("details.menu").evaluate("m => m.open")
