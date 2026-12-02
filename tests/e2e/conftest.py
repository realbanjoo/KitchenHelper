"""Shared setup for the browser tests: one Chromium, and Django allowed beside Playwright."""

import os
from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Browser, sync_playwright

CHROMIUM = os.environ.get("KH_E2E_CHROMIUM", "/opt/pw-browsers/chromium")


@pytest.fixture(scope="module", autouse=True)
def allow_database_next_to_playwright() -> Iterator[None]:
    """Playwright's sync API runs an event loop; Django must be told that is fine here."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        yield


@pytest.fixture(autouse=True)
def no_background_prefetch(settings: Any) -> None:
    """Pages are not fetched in the background unless a test is about exactly that.

    The in-memory test database locks tables between threads, so stray requests make other
    journeys flaky. Real servers (SQLite file in WAL mode, or PostgreSQL) are not affected.
    """
    settings.OFFLINE_PREFETCH = False


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
        yield chromium
        chromium.close()
