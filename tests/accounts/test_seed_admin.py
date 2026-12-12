"""Tests for the seed_admin management command (first admin at deployment)."""

from collections.abc import Callable
from io import StringIO
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

User = get_user_model()
STRONG_PASSWORD = "initial-admin-passphrase-91"


@pytest.fixture
def admin_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KH_ADMIN_EMAIL", "Admin@Example.org")
    monkeypatch.setenv("KH_ADMIN_NAME", "Site Admin")
    monkeypatch.setenv("KH_ADMIN_PASSWORD", STRONG_PASSWORD)


def run_command() -> str:
    out, err = StringIO(), StringIO()
    call_command("seed_admin", stdout=out, stderr=err)
    return out.getvalue() + err.getvalue()


def test_creates_an_admin_who_must_change_the_password(admin_env: None) -> None:
    run_command()
    admin = User.objects.get(email="admin@example.org")
    assert (admin.is_staff, admin.is_superuser, admin.is_active) == (True, True, True)
    assert admin.must_change_password is True
    assert admin.display_name == "Site Admin"
    assert admin.check_password(STRONG_PASSWORD)


def test_running_again_changes_nothing(admin_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    run_command()
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "a-different-passphrase-55")
    run_command()
    assert User.objects.filter(is_superuser=True).count() == 1
    assert User.objects.get(email="admin@example.org").check_password(STRONG_PASSWORD)


def test_does_nothing_when_another_admin_already_exists(
    admin_env: None, make_user: Callable[..., Any]
) -> None:
    make_user(email="boss@example.org", is_staff=True, is_superuser=True)
    run_command()
    assert not User.objects.filter(email="admin@example.org").exists()


def test_ordinary_users_do_not_prevent_seeding(
    admin_env: None, make_user: Callable[..., Any]
) -> None:
    make_user(email="friend@example.org")
    run_command()
    assert User.objects.filter(email="admin@example.org", is_superuser=True).exists()


@pytest.mark.parametrize("missing", ["KH_ADMIN_EMAIL", "KH_ADMIN_PASSWORD"])
def test_a_missing_variable_stops_the_command_and_names_it(
    admin_env: None, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    with pytest.raises(CommandError, match=missing):
        run_command()
    assert User.objects.count() == 0


def test_a_weak_password_is_refused_without_echoing_it(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "weakpass")
    with pytest.raises(CommandError) as error:
        run_command()
    assert "weakpass" not in str(error.value)
    assert User.objects.count() == 0


def test_the_command_output_never_contains_the_password(admin_env: None) -> None:
    assert STRONG_PASSWORD not in run_command()


def test_a_superuser_who_is_not_staff_does_not_count_as_an_admin(
    admin_env: None, make_user: Callable[..., Any]
) -> None:
    make_user(email="odd@example.org", is_superuser=True, is_staff=False)
    run_command()
    assert User.objects.filter(email="admin@example.org", is_staff=True).exists()


def test_the_forced_password_change_can_be_switched_off_for_throwaway_servers(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KH_ADMIN_MUST_CHANGE_PASSWORD", "false")
    out = run_command()
    admin = User.objects.get(email="admin@example.org")
    assert admin.must_change_password is False
    assert "change is required" not in out


# --- Syncing the password on a server that already has the admin (preview servers) ---------------


def test_syncing_sets_the_admin_password_from_the_settings_even_when_the_admin_exists(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_command()
    monkeypatch.setenv("KH_ADMIN_SYNC_PASSWORD", "true")
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "a-different-passphrase-55")
    monkeypatch.setenv("KH_ADMIN_MUST_CHANGE_PASSWORD", "false")
    out = run_command()
    admin = User.objects.get(email="admin@example.org")
    assert admin.check_password("a-different-passphrase-55")
    assert not admin.check_password(STRONG_PASSWORD)
    assert admin.must_change_password is False
    assert "synced" in out and "a-different-passphrase-55" not in out
    assert User.objects.filter(is_superuser=True).count() == 1


def test_syncing_unblocks_the_admin_and_matches_the_email_in_any_case(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_command()
    User.objects.filter(email="admin@example.org").update(is_active=False)
    monkeypatch.setenv("KH_ADMIN_SYNC_PASSWORD", "true")
    monkeypatch.setenv("KH_ADMIN_EMAIL", "ADMIN@example.ORG")
    run_command()
    assert User.objects.get(email="admin@example.org").is_active is True


def test_syncing_creates_the_admin_when_it_is_missing_even_if_another_admin_exists(
    admin_env: None, monkeypatch: pytest.MonkeyPatch, make_user: Callable[..., Any]
) -> None:
    make_user(email="boss@example.org", is_staff=True, is_superuser=True)
    monkeypatch.setenv("KH_ADMIN_SYNC_PASSWORD", "true")
    run_command()
    assert User.objects.get(email="admin@example.org").check_password(STRONG_PASSWORD)


def test_without_the_sync_switch_an_existing_admin_is_never_touched(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_command()
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "a-different-passphrase-55")
    run_command()
    assert User.objects.get(email="admin@example.org").check_password(STRONG_PASSWORD)


def test_syncing_accepts_a_short_password_for_throwaway_preview_servers(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_command()
    monkeypatch.setenv("KH_ADMIN_SYNC_PASSWORD", "true")
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "abc")
    assert "synced" in run_command()
    assert User.objects.get(email="admin@example.org").check_password("abc")


def test_without_sync_a_weak_password_is_still_refused(
    admin_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "weakpass")
    with pytest.raises(CommandError) as weak:
        run_command()
    assert "weakpass" not in str(weak.value)


def test_syncing_refuses_a_non_admin_account(
    admin_env: None, monkeypatch: pytest.MonkeyPatch, make_user: Callable[..., Any]
) -> None:
    run_command()
    monkeypatch.setenv("KH_ADMIN_SYNC_PASSWORD", "true")
    make_user(email="friend@example.org")
    monkeypatch.setenv("KH_ADMIN_EMAIL", "friend@example.org")
    monkeypatch.setenv("KH_ADMIN_PASSWORD", "another-long-passphrase-66")
    with pytest.raises(CommandError, match="not an admin"):
        run_command()
