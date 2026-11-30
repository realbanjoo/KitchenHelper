"""Tests for the admin-only user tools in the Django admin site."""

from collections.abc import Callable
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client
from django.urls import reverse

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

User = get_user_model()
CHANGELIST = "admin:accounts_user_changelist"


def run_action(client: Client, action: str, *users: Any) -> Any:
    return client.post(
        reverse(CHANGELIST),
        {"action": action, "_selected_action": [str(user.pk) for user in users]},
        follow=True,
    )


@pytest.fixture
def signed_in_admin(client: Client, make_admin: Callable[..., Any]) -> Any:
    admin = make_admin(email="root@example.org")
    client.force_login(admin)
    return admin


def test_block_and_unblock_users(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    friend = make_user()
    run_action(client, "block_users", friend)
    friend.refresh_from_db()
    assert friend.is_active is False
    run_action(client, "unblock_users", friend)
    friend.refresh_from_db()
    assert friend.is_active is True


def test_an_admin_cannot_block_themselves(client: Client, signed_in_admin: Any) -> None:
    response = run_action(client, "block_users", signed_in_admin)
    signed_in_admin.refresh_from_db()
    assert signed_in_admin.is_active is True
    assert "cannot block yourself" in response.content.decode()


def test_blocking_keeps_the_user_but_does_not_delete_anything(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    friend = make_user()
    run_action(client, "block_users", friend)
    assert User.objects.filter(pk=friend.pk).exists()


def test_promote_to_admin_grants_admin_rights(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    friend = make_user()
    run_action(client, "promote_to_admin", friend)
    friend.refresh_from_db()
    assert (friend.is_staff, friend.is_superuser) == (True, True)


def test_show_reset_link_displays_a_usable_link_to_the_admin(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    friend = make_user(email="friend@example.org")
    response = run_action(client, "show_reset_link", friend)
    assert "/accounts/password/reset/" in response.content.decode()


def test_staff_without_superuser_rights_cannot_run_the_actions(
    client: Client, make_user: Callable[..., Any]
) -> None:
    helper = make_user(is_staff=True)
    helper.user_permissions.add(*Permission.objects.filter(content_type__app_label="accounts"))
    client.force_login(helper)
    friend = make_user()
    run_action(client, "block_users", friend)
    run_action(client, "promote_to_admin", friend)
    friend.refresh_from_db()
    assert (friend.is_active, friend.is_superuser) == (True, False)


def test_accounts_created_in_the_admin_must_change_their_password_at_first_sign_in(
    client: Client, signed_in_admin: Any
) -> None:
    client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "new@example.org",
            "display_name": "New Friend",
            "password1": "temporary-passphrase-63",
            "password2": "temporary-passphrase-63",
        },
    )
    created = User.objects.get(email="new@example.org")
    assert created.must_change_password is True
