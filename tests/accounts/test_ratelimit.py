"""Tests for rate limiting on sign-in and password reset."""

from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def attempt_login(client: Client, email: str, **extra: Any) -> int:
    response = client.post(
        reverse("accounts:login"), {"username": email, "password": "wrong-password-123"}, **extra
    )
    return int(response.status_code)


def test_repeated_failed_sign_ins_for_one_address_are_stopped(
    client: Client, make_user: Callable[..., Any]
) -> None:
    make_user(email="ana@example.org")
    statuses = [attempt_login(client, "ana@example.org") for _ in range(6)]
    assert statuses[:5] == [200] * 5
    assert statuses[5] == 403


def test_the_limit_applies_to_the_address_in_any_letter_case(
    client: Client, make_user: Callable[..., Any]
) -> None:
    make_user(email="ana@example.org")
    for _ in range(5):
        attempt_login(client, "ana@example.org")
    assert attempt_login(client, "ANA@Example.org") == 403


def test_other_addresses_are_not_affected_by_one_address_being_limited(
    client: Client, make_user: Callable[..., Any]
) -> None:
    make_user(email="ana@example.org")
    for _ in range(6):
        attempt_login(client, "ana@example.org")
    assert attempt_login(client, "marc@example.org") == 200


def test_one_client_cannot_try_unlimited_different_addresses(client: Client) -> None:
    statuses = [attempt_login(client, f"guess{number}@example.org") for number in range(31)]
    assert statuses[-1] == 403


def test_reset_requests_for_one_address_are_limited(client: Client) -> None:
    statuses = [
        client.post(reverse("accounts:password_reset"), {"email": "ana@example.org"}).status_code
        for _ in range(4)
    ]
    assert statuses[:3] == [302, 302, 302]
    assert statuses[3] == 403


def test_viewing_the_login_page_is_never_limited(client: Client) -> None:
    assert all(client.get(reverse("accounts:login")).status_code == 200 for _ in range(40))
