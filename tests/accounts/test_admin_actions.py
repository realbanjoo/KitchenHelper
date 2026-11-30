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


# --- Keeping at least one working admin, and never deleting accounts ----------------------------


def test_the_last_active_admin_cannot_be_blocked(make_admin: Callable[..., Any]) -> None:
    from accounts import services

    first, second = make_admin(email="a@example.org"), make_admin(email="b@example.org")
    services.block_user(actor=first, target=second)  # fine: the first admin stays active
    with pytest.raises(services.LastAdminError):
        services.block_user(actor=second, target=first)  # would leave nobody
    first.refresh_from_db()
    assert first.is_active is True


def test_the_admin_form_will_not_remove_the_last_admins_rights(
    make_admin: Callable[..., Any],
) -> None:
    from django.forms.models import model_to_dict

    from accounts.forms import AdminUserChangeForm

    only_admin = make_admin(email="solo@example.org")
    data = model_to_dict(only_admin)
    data["is_superuser"] = False
    form = AdminUserChangeForm(data, instance=only_admin)
    assert not form.is_valid()
    assert "at least one active admin" in str(form.errors)


def test_the_admin_form_allows_changes_while_another_admin_remains(
    make_admin: Callable[..., Any],
) -> None:
    from django.forms.models import model_to_dict

    from accounts.forms import AdminUserChangeForm

    make_admin(email="other@example.org")
    admin = make_admin(email="me@example.org")
    data = model_to_dict(admin)
    data["is_superuser"] = False
    assert AdminUserChangeForm(data, instance=admin).is_valid()


def test_accounts_cannot_be_deleted_in_the_admin(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    friend = make_user()
    delete_page = client.get(reverse("admin:accounts_user_delete", args=[friend.pk]))
    assert delete_page.status_code == 403
    changelist = client.get(reverse(CHANGELIST))
    assert "delete_selected" not in changelist.content.decode()
    assert User.objects.filter(pk=friend.pk).exists()
