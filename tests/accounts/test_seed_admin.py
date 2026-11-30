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
