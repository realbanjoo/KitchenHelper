"""Tests for the core views: health check, web app manifest and service worker."""

from typing import Any
from unittest.mock import patch

import pytest
from django.contrib.staticfiles import finders
from django.db import OperationalError
from django.test import Client


@pytest.mark.integration
@pytest.mark.django_db
def test_healthz_reports_ok_without_signing_in(client: Client) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.integration
def test_healthz_reports_503_when_the_database_is_unavailable(client: Client) -> None:
    with patch("core.views.connection") as connection:
        connection.cursor.side_effect = OperationalError("database is locked")
        response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


@pytest.mark.integration
def test_manifest_is_valid_json_with_the_required_keys(client: Client) -> None:
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/manifest+json")
    manifest = response.json()
    assert manifest["name"] == "KitchenHelper"
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes


@pytest.mark.unit
@pytest.mark.parametrize("name", ["icon-192.png", "icon-512.png"])
def test_manifest_icons_exist_as_static_files(name: str) -> None:
    assert finders.find(f"core/icons/{name}") is not None


@pytest.mark.integration
def test_service_worker_is_served_from_the_root_as_javascript(client: Client) -> None:
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/javascript")
    assert "no-cache" in response["Cache-Control"]
    assert b"fetch" in response.content


@pytest.mark.integration
def test_service_worker_never_saves_redirects_or_failed_pages(client: Client) -> None:
    script = client.get("/sw.js").content.decode()
    assert "/offline/" in script
    assert "response.status === 200" in script and "response.redirected" in script
    assert '"clear"' in script


@pytest.mark.integration
def test_the_offline_page_is_public(client: Client) -> None:
    response = client.get("/offline/")
    assert response.status_code == 200
    assert "offline" in response.content.decode().lower()


@pytest.mark.integration
@pytest.mark.parametrize(
    ("language", "heading"), [("en", "Something went wrong"), ("fr", "Un problème est survenu")]
)
def test_the_server_error_page_is_standalone_and_translated(language: str, heading: str) -> None:
    from django.test import override_settings
    from django.utils import translation

    from core import views

    with translation.override(language), override_settings(DEBUG=False):
        from django.http import HttpRequest

        response = views.server_error(HttpRequest())
    assert response.status_code == 500
    assert heading in response.content.decode()


@pytest.mark.integration
@pytest.mark.django_db
def test_the_offline_page_is_the_same_for_everyone(client: Client) -> None:
    from django.contrib.auth import get_user_model

    ana = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana Unique", password="household-cook-passphrase-52"
    )
    client.force_login(ana)
    body = client.get("/offline/").content.decode()
    assert "Ana Unique" not in body and "csrfmiddlewaretoken" not in body


# --- Fully offline (part A): which pages are saved, and flash messages stay out of them -------


@pytest.mark.integration
def test_the_worker_saves_household_pages_but_not_forms_or_accounts(client: Client) -> None:
    script = client.get("/sw.js").content.decode()
    assert "SAVED_PAGE" in script and "NEVER_SAVED" in script and "MAX_PAGES" in script
    for word in ("stock", "recipes", "plan", "groceries", "tools", "more"):
        assert word in script
    for excluded in ("/add/", "/new/", "/edit/", "/invite", "/leave", "/join"):
        assert excluded.strip("/") in script
    assert "kh-saved" in script and "X-KH-Prefetch" in script
    assert "messages" in script  # flash messages are cut from the saved copy


@pytest.mark.integration
@pytest.mark.django_db
def test_a_prefetch_request_does_not_use_up_flash_messages(client: Client) -> None:
    from django.contrib.auth import get_user_model

    ana = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    client.force_login(ana)
    client.post("/households/new/", {"name": "Casa"})  # queues "Household created."
    background = client.get("/households/", headers={"X-KH-Prefetch": "1"})
    assert "Household created." not in background.content.decode()
    assert "Household created." in client.get("/households/").content.decode()


@pytest.mark.integration
@pytest.mark.django_db
def test_pages_carry_the_signed_in_user_for_the_prefetcher(client: Client) -> None:
    from django.contrib.auth import get_user_model

    ana = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    assert "data-user" not in client.get("/accounts/login/").content.decode()
    client.force_login(ana)
    assert f'data-user="{ana.pk}"' in client.get("/households/").content.decode()


@pytest.mark.integration
@pytest.mark.django_db
def test_background_prefetch_can_be_switched_off(client: Client, settings: Any) -> None:
    from django.contrib.auth import get_user_model

    ana = get_user_model().objects.create_user(
        email="ana@example.org", display_name="Ana", password="household-cook-passphrase-52"
    )
    client.force_login(ana)
    assert "data-prefetch" in client.get("/households/").content.decode()
    settings.OFFLINE_PREFETCH = False
    assert "data-prefetch" not in client.get("/households/").content.decode()
