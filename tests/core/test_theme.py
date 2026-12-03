"""Tests for the theme choice: the cookie view, the page markup and the stand-alone pages."""

import re
from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import translation

from tests.core.test_frontend import _themes


def _hex(token: str) -> str:
    return token.lower()


STATIC = Path(__file__).resolve().parents[2] / "core" / "static" / "core"


def _theme_items(page: str) -> dict[str, str]:
    """Map each theme button value to its whole tag, so a test can see which is current."""
    return {
        match.group(1): match.group(0)
        for match in re.finditer(r'<button[^>]*name="theme" value="(\w+)"[^>]*>', page)
    }


def _html_tag(page: str) -> str:
    return re.search(r"<html[^>]*>", page).group(0)  # type: ignore[union-attr]


@pytest.mark.integration
def test_choosing_dark_stores_a_cookie_the_page_script_can_read(client: Client) -> None:
    response = client.post(reverse("core:set_theme"), {"theme": "dark", "next": "/healthz"})
    assert response.status_code == 302
    assert response["Location"] == "/healthz"
    cookie = response.cookies["kh_theme"]
    assert cookie.value == "dark"
    assert cookie["max-age"] == 60 * 60 * 24 * 365
    assert cookie["samesite"] == "Lax"
    assert not cookie["httponly"]


@pytest.mark.integration
def test_choosing_light_stores_light(client: Client) -> None:
    response = client.post(reverse("core:set_theme"), {"theme": "light", "next": "/healthz"})
    assert response.cookies["kh_theme"].value == "light"


@pytest.mark.integration
def test_choosing_system_removes_the_cookie(client: Client) -> None:
    client.cookies["kh_theme"] = "dark"
    response = client.post(reverse("core:set_theme"), {"theme": "system", "next": "/healthz"})
    assert response.cookies["kh_theme"].value == ""
    assert response.cookies["kh_theme"]["max-age"] == 0


@pytest.mark.integration
def test_an_unknown_theme_sets_nothing_and_still_goes_back(client: Client) -> None:
    response = client.post(reverse("core:set_theme"), {"theme": "purple", "next": "/healthz"})
    assert response.status_code == 302
    assert "kh_theme" not in response.cookies


@pytest.mark.integration
@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example/", "javascript:1"])
def test_the_theme_view_does_not_redirect_off_site(client: Client, target: str) -> None:
    response = client.post(reverse("core:set_theme"), {"theme": "dark", "next": target})
    assert response["Location"] == "/"


@pytest.mark.integration
def test_the_theme_view_rejects_get(client: Client) -> None:
    assert client.get(reverse("core:set_theme")).status_code == 405


@pytest.mark.integration
@pytest.mark.django_db
@pytest.mark.parametrize("choice", ["dark", "light"])
def test_a_chosen_theme_is_on_the_html_tag_and_marked_current(client: Client, choice: str) -> None:
    client.cookies["kh_theme"] = choice
    page = client.get(reverse("accounts:login")).content.decode()
    assert f'data-theme="{choice}"' in _html_tag(page)
    items = _theme_items(page)
    assert set(items) == {"system", "light", "dark"}
    assert 'aria-pressed="true"' in items[choice]
    assert all('aria-pressed="false"' in tag for name, tag in items.items() if name != choice)


@pytest.mark.integration
@pytest.mark.django_db
@pytest.mark.parametrize("cookie", [None, "bogus", '"><script>alert(1)</script>'])
def test_no_or_a_bad_cookie_means_system_and_nothing_is_echoed(
    client: Client, cookie: str | None
) -> None:
    extra = {} if cookie is None else {"HTTP_COOKIE": f"kh_theme={cookie}"}  # sent as is
    page = client.get(reverse("accounts:login"), **extra).content.decode()
    assert "data-theme=" not in _html_tag(page)
    assert "<script>alert(1)" not in page
    assert 'aria-pressed="true"' in _theme_items(page)["system"]


@pytest.mark.integration
@pytest.mark.django_db
def test_the_theme_script_loads_first_in_the_head_without_defer(client: Client) -> None:
    head = client.get(reverse("accounts:login")).content.decode().split("</head>")[0]
    tag = re.search(r"<script[^>]*core/theme\.js[^>]*>", head)
    assert tag is not None
    assert "defer" not in tag.group(0) and "async" not in tag.group(0)
    assert tag.start() < head.index("core/app.css")


@pytest.mark.integration
@pytest.mark.django_db
def test_the_menu_labels_are_translated_into_french(client: Client) -> None:
    client.cookies["django_language"] = "fr"
    page = client.get(reverse("accounts:login")).content.decode()
    for word in ("Thème", "Système", "Clair", "Sombre"):
        assert word in page
    translation.deactivate_all()


@pytest.mark.integration
def test_a_secure_request_gets_a_secure_cookie(client: Client) -> None:
    response = client.post(reverse("core:set_theme"), {"theme": "dark"}, secure=True)
    assert response.cookies["kh_theme"]["secure"]


@pytest.mark.integration
@pytest.mark.parametrize("template", ["core/offline.html", "500.html"])
def test_stand_alone_pages_follow_the_choice_too(template: str) -> None:
    from django.template.loader import render_to_string

    html = render_to_string(template)
    assert "kh_theme" in html
    assert ':root[data-theme="dark"]' in html
    assert ':root:not([data-theme="light"])' in html
    dark = _themes()["dark"]
    assert f"background: {_hex(dark['paper'])}" in html
    assert f"color: {_hex(dark['ink'])}" in html
    assert f"color: {_hex(dark['link'])}" in html


@pytest.mark.integration
@pytest.mark.django_db
def test_language_and_theme_are_two_submenus_with_an_icon_each(client: Client) -> None:
    page = client.get(reverse("accounts:login")).content.decode()
    submenus = re.findall(r'<details class="submenu".*?</details>', page, re.S)
    assert len(submenus) == 2
    language, theme = submenus
    assert (
        "Language" in language and 'name="language"' in language and 'name="theme"' not in language
    )
    assert "Theme" in theme and 'name="theme"' in theme and 'name="language"' not in theme
    for submenu in submenus:
        assert submenu.count("<svg") == 1 and 'aria-hidden="true"' in submenu


@pytest.mark.integration
@pytest.mark.django_db
def test_the_submenus_stay_labelled_and_the_current_choice_is_marked(client: Client) -> None:
    client.cookies["kh_theme"] = "dark"
    page = client.get(reverse("accounts:login")).content.decode()
    assert 'aria-pressed="true"' in _theme_items(page)["dark"]
    assert re.search(r'<button[^>]*value="en"[^>]*aria-current="true"', page)
