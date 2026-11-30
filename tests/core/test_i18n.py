"""Tests for language handling and localized catalog names."""

from types import SimpleNamespace

import pytest
from django.conf import settings
from django.test import Client
from django.utils import translation

from core.i18n import pick_name
from core.templatetags.kh_i18n import localized_name


@pytest.mark.unit
def test_english_and_french_are_the_available_languages() -> None:
    assert [code for code, _ in settings.LANGUAGES] == ["en", "fr"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("language", "expected"),
    [("fr", "Oignon"), ("fr-fr", "Oignon"), ("en", "Onion"), ("de", "Onion")],
)
def test_pick_name_follows_the_active_language(language: str, expected: str) -> None:
    assert pick_name("Onion", "Oignon", language) == expected


@pytest.mark.unit
def test_pick_name_falls_back_to_the_other_language_when_one_is_blank() -> None:
    assert pick_name("Onion", "", "fr") == "Onion"
    assert pick_name("", "Oignon", "en") == "Oignon"


@pytest.mark.unit
def test_localized_name_filter_uses_the_active_language() -> None:
    item = SimpleNamespace(name_en="Onion", name_fr="Oignon")
    with translation.override("fr"):
        assert localized_name(item) == "Oignon"
    with translation.override("en"):
        assert localized_name(item) == "Onion"


@pytest.mark.integration
def test_language_switch_view_stores_the_choice_in_a_cookie(client: Client) -> None:
    response = client.post("/i18n/setlang/", {"language": "fr", "next": "/healthz"})
    assert response.status_code == 302
    assert response.cookies[settings.LANGUAGE_COOKIE_NAME].value == "fr"


@pytest.mark.integration
def test_language_switch_view_rejects_get_requests(client: Client) -> None:
    assert client.get("/i18n/setlang/").status_code == 405
