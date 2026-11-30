"""Tests for the user model and manager."""

from collections.abc import Callable
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

User = get_user_model()


def test_create_user_lowercases_the_email_hashes_the_password_and_sets_defaults(
    default_password: str,
) -> None:
    user = User.objects.create_user(
        email="Ana@Example.ORG", display_name="Ana", password=default_password
    )
    assert user.email == "ana@example.org"
    assert user.check_password(default_password)
    assert user.password != default_password
    assert (user.language, user.is_active, user.is_staff) == ("en", True, False)
    assert user.must_change_password is False


def test_create_user_requires_an_email() -> None:
    with pytest.raises(ValueError, match="email"):
        User.objects.create_user(email="", display_name="Nobody", password="x")


def test_emails_that_differ_only_in_case_are_duplicates(make_user: Callable[..., Any]) -> None:
    make_user(email="ana@example.org")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(email="ANA@example.org", display_name="Other", password="x")


def test_saving_a_directly_built_user_lowercases_the_email() -> None:
    user = User(email="Marc@Example.org", display_name="Marc")
    user.set_unusable_password()
    user.save()
    assert User.objects.get(pk=user.pk).email == "marc@example.org"


def test_create_superuser_sets_the_admin_flags(default_password: str) -> None:
    admin = User.objects.create_superuser(
        email="root@example.org", display_name="Root", password=default_password
    )
    assert (admin.is_staff, admin.is_superuser, admin.is_admin) == (True, True, True)


def test_create_superuser_refuses_to_clear_staff_status() -> None:
    with pytest.raises(ValueError, match="is_staff"):
        User.objects.create_superuser(
            email="root@example.org", display_name="Root", password="x", is_staff=False
        )


def test_staff_without_superuser_rights_is_not_an_admin(make_user: Callable[..., Any]) -> None:
    assert make_user(is_staff=True).is_admin is False
