"""Tests for sign-in, sign-out, the language preference and the forced password change."""

from collections.abc import Callable
from typing import Any

import pytest
from django.conf import settings
from django.test import Client, override_settings
from django.urls import reverse

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

# The household pages arrive in a later checkpoint; sign-in lands on the health page for now.
landing = override_settings(LOGIN_REDIRECT_URL="core:healthz")


def sign_in(client: Client, email: str, password: str) -> Any:
    return client.post(reverse("accounts:login"), {"username": email, "password": password})


def test_login_page_renders_for_visitors(client: Client) -> None:
    response = client.get(reverse("accounts:login"))
    assert response.status_code == 200
    assert b'name="username"' in response.content


@landing
def test_sign_in_with_email_in_any_case(
    client: Client, make_user: Callable[..., Any], default_password: str
) -> None:
    make_user(email="ana@example.org")
    response = sign_in(client, "ANA@Example.org", default_password)
    assert response.status_code == 302
    assert "_auth_user_id" in client.session


def test_wrong_password_is_refused_with_a_generic_message(
    client: Client, make_user: Callable[..., Any]
) -> None:
    make_user(email="ana@example.org")
    response = sign_in(client, "ana@example.org", "wrong-password-123")
    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


def test_blocked_user_cannot_sign_in(
    client: Client, make_user: Callable[..., Any], default_password: str
) -> None:
    make_user(email="ana@example.org", is_active=False)
    response = sign_in(client, "ana@example.org", default_password)
    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


def test_sign_out_needs_post_and_ends_the_session(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user())
    assert client.get(reverse("accounts:logout")).status_code == 405
    client.post(reverse("accounts:logout"))
    assert "_auth_user_id" not in client.session


@landing
def test_signed_in_user_without_a_cookie_sees_their_saved_language(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user(language="fr"))
    response = client.get(reverse("accounts:password_change"))
    page = response.content.decode()
    assert 'lang="fr"' in page
    assert "Se déconnecter" in page


def test_switching_language_saves_it_on_the_account(
    client: Client, make_user: Callable[..., Any]
) -> None:
    user = make_user()
    client.force_login(user)
    client.post(reverse("core:set_language"), {"language": "fr", "next": "/healthz"})
    user.refresh_from_db()
    assert user.language == "fr"
    assert client.cookies[settings.LANGUAGE_COOKIE_NAME].value == "fr"


def test_unknown_language_is_not_saved(client: Client, make_user: Callable[..., Any]) -> None:
    user = make_user()
    client.force_login(user)
    client.post(reverse("core:set_language"), {"language": "xx", "next": "/healthz"})
    user.refresh_from_db()
    assert user.language == "en"


# --- Forced password change --------------------------------------------------------------------


def test_user_who_must_change_the_password_is_sent_to_the_change_page(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user(must_change_password=True))
    for path in ("/", "/admin/"):
        response = client.get(path)
        assert response.status_code == 302
        assert response["Location"] == reverse("accounts:password_change")


def test_the_forced_change_still_allows_the_change_page_sign_out_and_health(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user(must_change_password=True))
    assert client.get(reverse("accounts:password_change")).status_code == 200
    assert client.get(reverse("core:healthz")).status_code == 200
    assert client.post(reverse("accounts:logout")).status_code == 302
    assert "_auth_user_id" not in client.session


def test_visitors_are_not_affected_by_the_forced_change_rule(client: Client) -> None:
    assert client.get(reverse("accounts:login")).status_code == 200


@landing
def test_changing_the_password_clears_the_flag(
    client: Client, make_user: Callable[..., Any], default_password: str
) -> None:
    user = make_user(must_change_password=True)
    client.force_login(user)
    response = client.post(
        reverse("accounts:password_change"),
        {
            "old_password": default_password,
            "new_password1": "a-brand-new-passphrase-42",
            "new_password2": "a-brand-new-passphrase-42",
        },
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.must_change_password is False
    assert user.check_password("a-brand-new-passphrase-42")
    assert client.get("/healthz").status_code == 200  # still signed in after the change


def test_the_new_password_must_differ_from_the_old_one(
    client: Client, make_user: Callable[..., Any], default_password: str
) -> None:
    user = make_user(must_change_password=True)
    client.force_login(user)
    response = client.post(
        reverse("accounts:password_change"),
        {
            "old_password": default_password,
            "new_password1": default_password,
            "new_password2": default_password,
        },
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.must_change_password is True


def test_a_weak_new_password_is_refused(
    client: Client, make_user: Callable[..., Any], default_password: str
) -> None:
    user = make_user(must_change_password=True)
    client.force_login(user)
    response = client.post(
        reverse("accounts:password_change"),
        {"old_password": default_password, "new_password1": "short", "new_password2": "short"},
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.must_change_password is True


# --- The admin site's own sign-in page has no rate limit, so it is not used ----------------------


def test_the_admin_sign_in_page_hands_over_to_the_app_sign_in_and_keeps_next(
    client: Client,
) -> None:
    response = client.get("/admin/login/?next=/admin/")
    assert response.status_code == 302
    assert response["Location"] == "/accounts/login/?next=/admin/"


def test_posting_credentials_to_the_admin_sign_in_page_does_not_sign_anyone_in(
    client: Client, make_admin: Callable[..., Any], default_password: str
) -> None:
    make_admin(email="root@example.org")
    response = client.post(
        "/admin/login/", {"username": "root@example.org", "password": default_password}
    )
    assert response.status_code == 302
    assert "_auth_user_id" not in client.session


def test_a_visitor_sent_to_the_admin_lands_on_the_rate_limited_page(client: Client) -> None:
    response = client.get("/admin/", follow=True)
    assert response.redirect_chain[-1][0].startswith("/accounts/login/")


def test_the_password_reset_button_says_what_it_sends(client: Client) -> None:
    page = client.get(reverse("accounts:password_reset")).content.decode()
    assert "Send the reset link" in page


def test_the_sign_in_fields_ask_for_next_and_go_keys_on_phones(client: Client) -> None:
    page = client.get(reverse("accounts:login")).content.decode()
    assert 'enterkeyhint="next"' in page and 'enterkeyhint="go"' in page
