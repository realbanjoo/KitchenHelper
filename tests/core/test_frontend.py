"""Tests for the shared page frame, the sign-in page and the colour tokens."""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

STATIC = Path(__file__).resolve().parents[2] / "core" / "static" / "core"
CSS = STATIC / "app.css"  # the tokens and the shared parts


# --- Page frame ----------


@pytest.mark.integration
@pytest.mark.django_db
def test_every_page_has_a_skip_link_a_main_landmark_and_both_theme_colours(client: Client) -> None:
    page = client.get(reverse("accounts:login")).content.decode()
    assert 'href="#main"' in page
    assert '<main id="main"' in page
    assert page.count('name="theme-color"') == 2


@pytest.mark.integration
@pytest.mark.django_db
def test_the_menu_holds_sign_out_and_languages_with_their_real_names(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user(display_name="Ana Dupont"))
    page = client.get(reverse("households:list")).content.decode()
    assert '<details class="menu">' in page
    assert "Ana Dupont" in page
    assert 'lang="fr"' in page and "Français" in page and "English" in page
    assert page.index('class="menu"') < page.index(reverse("accounts:logout"))


@pytest.mark.integration
@pytest.mark.django_db
def test_the_households_link_is_also_in_the_menu_for_narrow_screens(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user())
    page = client.get(reverse("households:list")).content.decode()
    assert re.search(r'<a class="menu-mobile-only" href="/households/">', page)


@pytest.mark.integration
@pytest.mark.django_db
def test_visitors_get_the_language_menu_but_no_account_links(client: Client) -> None:
    page = client.get(reverse("accounts:login")).content.decode()
    assert "Français" in page
    assert reverse("accounts:logout") not in page


@pytest.mark.integration
@pytest.mark.django_db
def test_messages_are_announced_to_screen_readers(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user())
    client.post(reverse("households:create"), {"name": "Flat 4B"})
    page = client.get(reverse("households:list")).content.decode()
    assert 'role="status"' in page


@pytest.mark.integration
@pytest.mark.django_db
def test_the_small_script_is_loaded_with_translated_labels(client: Client) -> None:
    page = client.get(reverse("accounts:login")).content.decode()
    assert "core/ui.js" in page
    assert 'data-show="Show"' in page and 'data-hide="Hide"' in page


# --- Sign-in ----------


@pytest.mark.integration
@pytest.mark.django_db
def test_a_wrong_password_gets_a_plain_announced_message(
    client: Client, make_user: Callable[..., Any]
) -> None:
    make_user(email="ana@example.org")
    page = client.post(
        reverse("accounts:login"), {"username": "ana@example.org", "password": "wrong-one-123"}
    ).content.decode()
    assert "Email or password is not right." in page
    assert 'role="alert"' in page
    assert "case-sensitive" not in page


# --- Admin site ----------


@pytest.mark.integration
@pytest.mark.django_db
def test_the_admin_site_wears_the_app_colours_and_name(
    client: Client, make_admin: Callable[..., Any]
) -> None:
    client.force_login(make_admin())
    page = client.get(reverse("admin:index")).content.decode()
    assert "core/admin.css" in page
    assert "KitchenHelper" in page


# --- Colour contrast ----------


def _tokens(block: str) -> dict[str, str]:
    return dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})", block))


DARK_MEDIA = "@media (prefers-color-scheme: dark)"
DARK_CHOSEN = ':root[data-theme="dark"]'


def _block(css: str, start: str) -> str:
    """The text of the rule that opens at ``start``, up to its closing brace."""
    begin = css.index(start)
    depth = 0
    for index in range(css.index("{", begin), len(css)):
        depth += {"{": 1, "}": -1}.get(css[index], 0)
        if depth == 0:
            return css[begin : index + 1]
    raise AssertionError(f"unclosed block: {start}")


def _themes() -> dict[str, dict[str, str]]:
    css = CSS.read_text(encoding="utf-8")
    light = _tokens(css[: css.index(DARK_MEDIA)])
    dark = {**light, **_tokens(_block(css, DARK_CHOSEN))}
    return {"light": light, "dark": dark}


@pytest.mark.unit
def test_the_two_copies_of_the_dark_colours_are_identical() -> None:
    css = CSS.read_text(encoding="utf-8")
    from_phone = _block(css, DARK_MEDIA)
    chosen = _block(css, DARK_CHOSEN)

    def declarations(block: str) -> set[str]:
        return set(re.findall(r"--[a-z0-9-]+:[^;]+;|(?<![-\w])color-scheme:\s*dark;", block))

    assert declarations(from_phone) == declarations(chosen)
    assert declarations(chosen)


@pytest.mark.unit
def test_a_chosen_light_theme_beats_a_dark_phone() -> None:
    css = CSS.read_text(encoding="utf-8")
    assert ':root:not([data-theme="light"])' in _block(css, DARK_MEDIA)


def _luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


TEXT_PAIRS = [
    ("ink", "paper"),
    ("ink", "surface"),
    ("muted", "paper"),
    ("muted", "surface"),
    ("link", "paper"),
    ("link", "surface"),
    ("on-primary", "primary"),
    ("on-danger", "danger"),
    ("on-header", "header"),
    ("badge-ink", "badge"),
    ("danger-text", "paper"),
    ("danger-text", "surface"),
    ("soon-ink", "soon"),
    ("expired-ink", "expired"),
    ("link", "primary-soft"),
    ("attention", "paper"),
    ("attention", "surface"),
    ("on-attention", "attention"),
]


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize(("foreground", "background"), TEXT_PAIRS)
def test_text_colours_pass_wcag_aa(theme: str, foreground: str, background: str) -> None:
    tokens = _themes()[theme]
    assert _contrast(tokens[foreground], tokens[background]) >= 4.5


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_focus_ring_is_visible_on_every_surface(theme: str) -> None:
    tokens = _themes()[theme]
    assert _contrast(tokens["focus"], tokens["paper"]) >= 3
    assert _contrast(tokens["focus"], tokens["surface"]) >= 3


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_edge_of_a_field_is_visible(theme: str) -> None:
    tokens = _themes()[theme]
    assert _contrast(tokens["field"], tokens["surface"]) >= 3


STYLESHEETS = (CSS, STATIC / "lists.css")
CSS_TEXT = "\n".join(sheet.read_text(encoding="utf-8") for sheet in STYLESHEETS)


@pytest.mark.unit
def test_every_colour_variable_the_stylesheet_uses_is_defined() -> None:
    defined = set(re.findall(r"--([a-z0-9-]+)\s*:", CSS_TEXT))
    used = set(re.findall(r"var\(--([a-z0-9-]+)", CSS_TEXT))
    assert used - defined == set()


@pytest.mark.unit
def test_transitions_name_their_properties_and_there_is_a_wide_screen_layout() -> None:
    assert "transition: all" not in CSS_TEXT and "transition-property: all" not in CSS_TEXT
    assert "@media (min-width: 48rem)" in CSS_TEXT and "@media (min-width: 64rem)" in CSS_TEXT


@pytest.mark.unit
@pytest.mark.parametrize("sheet", STYLESHEETS, ids=lambda sheet: sheet.name)
def test_every_stylesheet_stays_under_800_lines(sheet: Path) -> None:
    assert len(sheet.read_text(encoding="utf-8").splitlines()) < 800
