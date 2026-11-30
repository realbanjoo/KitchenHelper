"""Tests for password reset by email and the admin-built reset link."""

import re
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import Client, RequestFactory
from django.urls import reverse

from accounts.services import build_reset_link

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

NEW_PASSWORD = "another-long-passphrase-77"


def request_reset(client: Client, email: str) -> Any:
    return client.post(reverse("accounts:password_reset"), {"email": email})


def link_from_mail() -> str:
    match = re.search(r"https?://\S+/accounts/password/reset/\S+/\S+/", mail.outbox[0].body)
    assert match, "no reset link in the email"
    return match.group(0)


def use_link(client: Client, link: str, password: str = NEW_PASSWORD) -> Any:
    path = "/" + link.split("/", 3)[3]
    response = client.get(path, follow=True)  # Django swaps the token for a session on first visit
    if response.status_code != 200 or b'name="new_password1"' not in response.content:
        return response
    return client.post(
        response.redirect_chain[-1][0] if response.redirect_chain else path,
        {"new_password1": password, "new_password2": password},
    )


def test_reset_email_is_sent_to_an_active_user(
    client: Client, make_user: Callable[..., Any]
) -> None:
    make_user(email="ana@example.org")
    response = request_reset(client, "ana@example.org")
    assert response.status_code == 302
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["ana@example.org"]


def test_unknown_addresses_get_the_same_answer_and_no_email(client: Client) -> None:
    response = request_reset(client, "nobody@example.org")
    assert response.status_code == 302
    assert response["Location"] == reverse("accounts:password_reset_done")
    assert mail.outbox == []


def test_blocked_users_get_no_reset_email(client: Client, make_user: Callable[..., Any]) -> None:
    make_user(email="ana@example.org", is_active=False)
    request_reset(client, "ana@example.org")
    assert mail.outbox == []


def test_following_the_emailed_link_sets_a_new_password_and_clears_the_forced_change(
    client: Client, make_user: Callable[..., Any]
) -> None:
    user = make_user(email="ana@example.org", must_change_password=True)
    request_reset(client, "ana@example.org")
    response = use_link(client, link_from_mail())
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert user.must_change_password is False


def test_a_reset_link_works_only_once(client: Client, make_user: Callable[..., Any]) -> None:
    make_user(email="ana@example.org")
    request_reset(client, "ana@example.org")
    link = link_from_mail()
    use_link(client, link)
    second = client.get("/" + link.split("/", 3)[3], follow=True)
    assert b'name="new_password1"' not in second.content


def test_an_expired_reset_link_is_refused(client: Client, make_user: Callable[..., Any]) -> None:
    make_user(email="ana@example.org")
    request_reset(client, "ana@example.org")
    link = link_from_mail()
    later = datetime.now() + timedelta(days=2)
    with patch.object(default_token_generator, "_now", return_value=later):
        page = client.get("/" + link.split("/", 3)[3], follow=True)
    assert b'name="new_password1"' not in page.content


def test_the_admin_built_link_lets_the_user_choose_a_new_password(
    client: Client, make_user: Callable[..., Any]
) -> None:
    user = make_user(email="ana@example.org")
    request = RequestFactory().get("/", HTTP_HOST="localhost")
    link = build_reset_link(request, user)
    assert link.startswith("http://localhost/accounts/password/reset/")
    response = use_link(client, link)
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
