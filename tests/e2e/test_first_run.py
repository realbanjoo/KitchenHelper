"""Browser test of the critical first-run path.

Sign in as the seeded admin, choose a new password, create a household, make an invite link and
switch to French. Run with ``uv run pytest -m e2e``; it uses the Chromium that is already
installed (set KH_E2E_CHROMIUM to point at another one). Never run ``playwright install``.
"""

import os
import re
from collections.abc import Iterator
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from playwright.sync_api import Browser, expect, sync_playwright

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

CHROMIUM = os.environ.get("KH_E2E_CHROMIUM", "/opt/pw-browsers/chromium")
FIRST_PASSWORD = "first-sign-in-passphrase-77"
NEW_PASSWORD = "my-own-new-passphrase-31"


@pytest.fixture(scope="module", autouse=True)
def allow_database_next_to_playwright() -> Iterator[None]:
    """Playwright's sync API runs an event loop; Django must be told that is fine here."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        yield


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
        yield chromium
        chromium.close()


def test_the_first_run_path_works_in_a_real_browser(browser: Browser, live_server: Any) -> None:
    get_user_model().objects.create_superuser(
        email="admin@example.org",
        display_name="Site Admin",
        password=FIRST_PASSWORD,
        must_change_password=True,
    )
    page = browser.new_page()
    page.goto(f"{live_server.url}/accounts/login/")

    # The Show button reveals what was typed, and Hide covers it again.
    page.fill('input[name="password"]', FIRST_PASSWORD)
    page.get_by_role("button", name="Show").click()
    expect(page.locator('input[name="password"]')).to_have_attribute("type", "text")
    page.get_by_role("button", name="Hide").click()
    expect(page.locator('input[name="password"]')).to_have_attribute("type", "password")

    # Sign in with the seeded admin: the app asks for a new password before anything else.
    page.fill('input[name="username"]', "admin@example.org")
    page.click('main button[type="submit"]')
    expect(page).to_have_url(re.compile(r"/accounts/password/change/$"))

    page.fill('input[name="old_password"]', FIRST_PASSWORD)
    page.fill('input[name="new_password1"]', NEW_PASSWORD)
    page.fill('input[name="new_password2"]', NEW_PASSWORD)
    page.click('main button[type="submit"]')
    expect(page).to_have_url(re.compile(r"/households/$"))
    expect(page.get_by_role("heading", name="My households")).to_be_visible()

    # Create a household and an invitation link.
    page.get_by_role("link", name="Create your first household").click()
    page.fill('input[name="name"]', "Casa Dupont")
    page.click('main button[type="submit"]')
    expect(page.get_by_role("heading", name="Casa Dupont")).to_be_visible()
    page.get_by_role("button", name="Create invite link").click()
    expect(page.locator("#invite-link")).to_have_value(re.compile(r"/join/"))
    expect(page.get_by_role("button", name="Copy link")).to_be_visible()

    # Removing someone asks first; here the only member is the admin, so check leaving instead.
    page.get_by_role("link", name="Leave this household").click()
    expect(page.get_by_role("heading", name="Leave Casa Dupont?")).to_be_visible()
    page.get_by_role("link", name="Cancel").click()
    expect(page.get_by_role("heading", name="Casa Dupont")).to_be_visible()

    # On the smallest phones nothing may force the page to scroll sideways.
    page.set_viewport_size({"width": 320, "height": 640})
    for path in ("/households/", page.url.replace(live_server.url, "")):
        page.goto(live_server.url + path)
        widths = page.evaluate(
            "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
        )
        assert widths[0] <= widths[1], f"{path} is wider than the screen: {widths}"
    page.set_viewport_size({"width": 1280, "height": 720})

    # Switch the interface to French from the menu.
    page.locator("summary").click()
    page.get_by_role("button", name="Français").click()
    page.locator("summary").click()
    expect(page.get_by_role("button", name="Se déconnecter")).to_be_visible()
    page.close()
