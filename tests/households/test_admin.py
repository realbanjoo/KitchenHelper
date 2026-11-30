"""Tests for the household tools in the Django admin site."""

from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from households import services
from households.models import Household, Membership, Role

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def signed_in_admin(client: Client, make_admin: Callable[..., Any]) -> Any:
    admin = make_admin(email="root@example.org")
    client.force_login(admin)
    return admin


def test_the_empty_households_filter_lists_only_households_without_members(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    services.create_household(creator=make_user(), name="Has People")
    empty = Household.objects.create(name="Ghost Town")
    page = client.get(reverse("admin:households_household_changelist") + "?members=none")
    content = page.content.decode()
    assert "Ghost Town" in content
    assert "Has People" not in content
    assert str(empty.pk)


def test_an_admin_can_delete_an_empty_household(client: Client, signed_in_admin: Any) -> None:
    empty = Household.objects.create(name="Ghost Town")
    url = reverse("admin:households_household_delete", args=[empty.pk])
    client.post(url, {"post": "yes"})
    assert not Household.objects.filter(pk=empty.pk).exists()


def test_the_admin_membership_editor_refuses_to_leave_a_household_without_a_moderator(
    client: Client, signed_in_admin: Any, make_user: Callable[..., Any]
) -> None:
    owner = make_user()
    household = services.create_household(creator=owner, name="Casa")
    membership = Membership.objects.get(household=household, user=owner)
    url = reverse("admin:households_household_change", args=[household.pk])
    response = client.post(
        url,
        {
            "name": "Casa",
            "memberships-TOTAL_FORMS": "1",
            "memberships-INITIAL_FORMS": "1",
            "memberships-MIN_NUM_FORMS": "0",
            "memberships-MAX_NUM_FORMS": "1000",
            "memberships-0-id": str(membership.pk),
            "memberships-0-household": str(household.pk),
            "memberships-0-user": str(owner.pk),
            "memberships-0-role": Role.MEMBER,
        },
    )
    membership.refresh_from_db()
    assert membership.role == Role.MODERATOR
    assert "at least one moderator" in response.content.decode()
