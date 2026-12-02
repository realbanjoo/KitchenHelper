"""Helper for the offline browser tests: wait until the service worker has saved pages."""

from playwright.sync_api import Page

SAVED_PATHS = (
    "caches.open('kh-pages-v1').then(c => c.keys()).then(k => k.map(r => new URL(r.url).pathname))"
)


def wait_until_saved(page: Page, paths: list[str]) -> None:
    """Wait for the worker (and the background pre-fetch) to have saved these pages."""
    for _ in range(80):
        if set(paths) <= set(page.evaluate(SAVED_PATHS)):
            return
        page.wait_for_timeout(250)
    missing = sorted(set(paths) - set(page.evaluate(SAVED_PATHS)))
    raise AssertionError(f"pages not saved: {missing}")
