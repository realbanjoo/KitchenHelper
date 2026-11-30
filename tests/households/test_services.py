"""Tests for household rules: membership, moderators and invitations."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from households import services
from households.errors import (
    AlreadyMemberError,
    InvitationExpiredError,
    InvitationUnknownError,
    InvitationUsedError,
    LastModeratorError,
    NotAMemberError,
    PermissionDeniedError,
)
from households.models import Invitation, Membership, Role

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

User = get_user_model()
STRONG_PASSWORD = "invited-friend-passphrase-52"


@pytest.fixture
def ana(make_user: Callable[..., Any]) -> Any:
    return make_user(email="ana@example.org", display_name="Ana")


@pytest.fixture
def marc(make_user: Callable[..., Any]) -> Any:
    return make_user(email="marc@example.org", display_name="Marc")


@pytest.fixture
def household(ana: Any) -> Any:
    return services.create_household(creator=ana, name="Casa Dupont")


def role_of(user: Any, household: Any) -> str | None:
    membership = Membership.objects.filter(user=user, household=household).first()
    return membership.role if membership else None


# --- Creating and leaving ---


def test_the_creator_becomes_the_first_moderator(ana: Any) -> None:
    household = services.create_household(creator=ana, name="  Casa Dupont  ")
    assert household.name == "Casa Dupont"
    assert household.created_by == ana
    assert role_of(ana, household) == Role.MODERATOR


def test_a_household_needs_a_name(ana: Any) -> None:
    with pytest.raises(ValueError, match="name"):
        services.create_household(creator=ana, name="   ")


def test_a_person_can_belong_to_several_households_with_different_roles(
    ana: Any, marc: Any, household: Any
) -> None:
    other = services.create_household(creator=marc, name="Chez Marc")
    invite, token = services.create_invitation(actor=marc, household=other)
    services.accept_invitation(raw_token=token, user=ana)
    assert role_of(ana, household) == Role.MODERATOR
    assert role_of(ana, other) == Role.MEMBER
    assert invite.pk is not None


def test_a_member_can_leave(ana: Any, marc: Any, household: Any) -> None:
    _, token = services.create_invitation(actor=ana, household=household)
    services.accept_invitation(raw_token=token, user=marc)
    services.leave_household(actor=marc, household=household)
    assert role_of(marc, household) is None


def test_the_only_moderator_cannot_leave(ana: Any, household: Any) -> None:
    with pytest.raises(LastModeratorError):
        services.leave_household(actor=ana, household=household)
    assert role_of(ana, household) == Role.MODERATOR


def test_leaving_a_household_you_are_not_in_is_refused(marc: Any, household: Any) -> None:
    with pytest.raises(NotAMemberError):
        services.leave_household(actor=marc, household=household)


# --- Moderator rules ---


@pytest.fixture
def household_with_marc(ana: Any, marc: Any, household: Any) -> Any:
    _, token = services.create_invitation(actor=ana, household=household)
    services.accept_invitation(raw_token=token, user=marc)
    return household


def test_a_moderator_can_promote_and_demote(ana: Any, marc: Any, household_with_marc: Any) -> None:
    services.promote_to_moderator(actor=ana, household=household_with_marc, target=marc)
    assert role_of(marc, household_with_marc) == Role.MODERATOR
    services.demote_moderator(actor=ana, household=household_with_marc, target=marc)
    assert role_of(marc, household_with_marc) == Role.MEMBER


def test_the_last_moderator_cannot_be_demoted(ana: Any, household_with_marc: Any) -> None:
    with pytest.raises(LastModeratorError):
        services.demote_moderator(actor=ana, household=household_with_marc, target=ana)
    assert role_of(ana, household_with_marc) == Role.MODERATOR


def test_the_last_moderator_cannot_be_removed(
    ana: Any, marc: Any, household_with_marc: Any
) -> None:
    services.promote_to_moderator(actor=ana, household=household_with_marc, target=marc)
    services.remove_member(actor=marc, household=household_with_marc, target=ana)
    with pytest.raises(LastModeratorError):
        services.remove_member(actor=marc, household=household_with_marc, target=marc)


def test_a_moderator_can_remove_a_member(ana: Any, marc: Any, household_with_marc: Any) -> None:
    services.remove_member(actor=ana, household=household_with_marc, target=marc)
    assert role_of(marc, household_with_marc) is None


def test_ordinary_members_cannot_manage_the_household(
    ana: Any, marc: Any, household_with_marc: Any
) -> None:
    for action in (
        services.promote_to_moderator,
        services.demote_moderator,
        services.remove_member,
    ):
        with pytest.raises(PermissionDeniedError):
            action(actor=marc, household=household_with_marc, target=ana)
    with pytest.raises(PermissionDeniedError):
        services.create_invitation(actor=marc, household=household_with_marc)


def test_outsiders_cannot_manage_a_household(
    ana: Any, household: Any, make_user: Callable[..., Any]
) -> None:
    outsider = make_user()
    with pytest.raises(PermissionDeniedError):
        services.remove_member(actor=outsider, household=household, target=ana)


def test_acting_on_someone_who_is_not_a_member_is_refused(
    ana: Any, marc: Any, household: Any
) -> None:
    with pytest.raises(NotAMemberError):
        services.promote_to_moderator(actor=ana, household=household, target=marc)


def test_admins_can_assign_a_moderator_in_any_household(
    marc: Any, household_with_marc: Any, make_admin: Callable[..., Any]
) -> None:
    admin = make_admin()
    services.promote_to_moderator(actor=admin, household=household_with_marc, target=marc)
    assert role_of(marc, household_with_marc) == Role.MODERATOR


def test_admins_can_invite_into_any_household(
    household: Any, make_admin: Callable[..., Any]
) -> None:
    _, token = services.create_invitation(actor=make_admin(), household=household)
    assert token


# --- Invitations ---


def test_only_a_hash_of_the_token_is_stored(ana: Any, household: Any) -> None:
    invitation, token = services.create_invitation(actor=ana, household=household)
    assert invitation.token_hash != token
    assert invitation.token_hash == services.hash_token(token)
    assert token not in invitation.token_hash
    assert len(token) >= 40


def test_an_invitation_lasts_24_hours(ana: Any, household: Any) -> None:
    now = timezone.now()
    invitation, _ = services.create_invitation(actor=ana, household=household, now=now)
    assert invitation.expires_at == now + timedelta(hours=24)


def test_a_new_user_joins_through_a_valid_invitation(ana: Any, household: Any) -> None:
    _, token = services.create_invitation(actor=ana, household=household)
    user, membership = services.accept_invitation_as_new_user(
        raw_token=token,
        email="Newbie@Example.org",
        display_name="Newbie",
        password=STRONG_PASSWORD,
        language="fr",
    )
    assert user.email == "newbie@example.org"
    assert user.language == "fr"
    assert user.check_password(STRONG_PASSWORD)
    assert membership.role == Role.MEMBER
    assert membership.household == household


def test_an_invitation_works_once(
    ana: Any, marc: Any, household: Any, make_user: Callable[..., Any]
) -> None:
    _, token = services.create_invitation(actor=ana, household=household)
    services.accept_invitation(raw_token=token, user=marc)
    with pytest.raises(InvitationUsedError):
        services.accept_invitation(raw_token=token, user=make_user())


def test_an_invitation_is_refused_one_second_after_24_hours(
    ana: Any, marc: Any, household: Any
) -> None:
    now = timezone.now()
    _, token = services.create_invitation(actor=ana, household=household, now=now)
    with pytest.raises(InvitationExpiredError):
        services.accept_invitation(
            raw_token=token, user=marc, now=now + timedelta(hours=24, seconds=1)
        )
    services.accept_invitation(
        raw_token=token, user=marc, now=now + timedelta(hours=23, minutes=59)
    )


def test_an_unknown_token_is_refused(marc: Any) -> None:
    with pytest.raises(InvitationUnknownError):
        services.accept_invitation(raw_token="not-a-real-token", user=marc)


def test_a_current_member_cannot_use_an_invitation_and_does_not_consume_it(
    ana: Any, household: Any
) -> None:
    invitation, token = services.create_invitation(actor=ana, household=household)
    with pytest.raises(AlreadyMemberError):
        services.accept_invitation(raw_token=token, user=ana)
    invitation.refresh_from_db()
    assert invitation.used_at is None


def test_a_bad_token_creates_no_user(ana: Any) -> None:
    with pytest.raises(InvitationUnknownError):
        services.accept_invitation_as_new_user(
            raw_token="nope",
            email="ghost@example.org",
            display_name="Ghost",
            password=STRONG_PASSWORD,
            language="en",
        )
    assert not User.objects.filter(email="ghost@example.org").exists()


def test_a_weak_password_creates_no_user_and_keeps_the_invitation(ana: Any, household: Any) -> None:
    invitation, token = services.create_invitation(actor=ana, household=household)
    with pytest.raises(ValueError, match="password"):
        services.accept_invitation_as_new_user(
            raw_token=token,
            email="weak@example.org",
            display_name="Weak",
            password="abc",
            language="en",
        )
    assert not User.objects.filter(email="weak@example.org").exists()
    invitation.refresh_from_db()
    assert invitation.used_at is None


def test_an_existing_email_must_sign_in_instead(ana: Any, marc: Any, household: Any) -> None:
    _, token = services.create_invitation(actor=ana, household=household)
    with pytest.raises(ValueError, match="already exists"):
        services.accept_invitation_as_new_user(
            raw_token=token,
            email="MARC@example.org",
            display_name="Marc again",
            password=STRONG_PASSWORD,
            language="en",
        )
    assert Invitation.objects.get(household=household).used_at is None


def test_members_and_admins_may_use_a_household_but_outsiders_may_not(
    ana: Any, marc: Any, household: Any, make_user: Callable[..., Any]
) -> None:
    services.require_member_or_admin(actor=ana, household=household)  # the moderator
    services.require_member_or_admin(
        actor=make_user(is_staff=True, is_superuser=True), household=household
    )
    with pytest.raises(PermissionDeniedError):
        services.require_member_or_admin(actor=marc, household=household)
