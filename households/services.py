"""Household rules: creating, membership, moderators and invitation links."""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.models import User
from households.errors import (
    AlreadyMemberError,
    InvalidSignUpError,
    InvitationExpiredError,
    InvitationUnknownError,
    InvitationUsedError,
    LastModeratorError,
    NotAMemberError,
    PermissionDeniedError,
)
from households.models import Household, Invitation, Membership, Role

logger = logging.getLogger(__name__)

INVITATION_TTL = timedelta(hours=24)
TOKEN_BYTES = 32


def _now(now: datetime | None) -> datetime:
    return now if now is not None else timezone.now()


# --- Who may do what -------------------------------------------------------------------------


def get_membership(*, household: Household, user: User) -> Membership | None:
    """Return the user's membership in the household, if any."""
    return Membership.objects.filter(household=household, user=user).first()


def can_manage(*, actor: User, household: Household) -> bool:
    """Admins and the household's moderators can manage it."""
    if actor.is_admin:
        return True
    membership = get_membership(household=household, user=actor)
    return membership is not None and membership.role == Role.MODERATOR


def require_can_manage(*, actor: User, household: Household) -> None:
    if not can_manage(actor=actor, household=household):
        raise PermissionDeniedError(_("Only a moderator of this household can do this."))


def require_member_or_admin(*, actor: User, household: Household) -> None:
    """Refuse anyone who is neither a member of the household nor an admin."""
    if actor.is_admin:
        return
    if get_membership(household=household, user=actor) is None:
        raise PermissionDeniedError(_("You are not a member of this household."))


def _require_member(*, household: Household, target: User) -> Membership:
    membership = get_membership(household=household, user=target)
    if membership is None:
        raise NotAMemberError(_("That person is not a member of this household."))
    return membership


def _ensure_not_last_moderator(membership: Membership) -> None:
    """Refuse a change that would leave the household without a moderator."""
    if membership.role != Role.MODERATOR:
        return
    # Lock the moderator rows so two simultaneous changes cannot both pass this check.
    moderators = list(
        Membership.objects.select_for_update().filter(
            household=membership.household, role=Role.MODERATOR
        )
    )
    if len(moderators) <= 1:
        raise LastModeratorError(
            _("A household needs at least one moderator. Make someone else a moderator first.")
        )


# --- Households and members ------------------------------------------------------------------


@transaction.atomic
def create_household(*, creator: User, name: str) -> Household:
    """Create a household; its creator is its first moderator."""
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("A household needs a name")
    household = Household.objects.create(name=cleaned, created_by=creator)
    Membership.objects.create(household=household, user=creator, role=Role.MODERATOR)
    logger.info("household created", extra={"household_id": str(household.pk)})
    return household


@transaction.atomic
def leave_household(*, actor: User, household: Household) -> None:
    """Leave a household. The only moderator cannot leave."""
    membership = get_membership(household=household, user=actor)
    if membership is None:
        raise NotAMemberError(_("You are not a member of this household."))
    _ensure_not_last_moderator(membership)
    membership.delete()


@transaction.atomic
def remove_member(*, actor: User, household: Household, target: User) -> None:
    """Remove a member from the household (moderators and admins only)."""
    require_can_manage(actor=actor, household=household)
    membership = _require_member(household=household, target=target)
    _ensure_not_last_moderator(membership)
    membership.delete()


@transaction.atomic
def promote_to_moderator(*, actor: User, household: Household, target: User) -> Membership:
    """Make a member a moderator."""
    require_can_manage(actor=actor, household=household)
    membership = _require_member(household=household, target=target)
    membership.role = Role.MODERATOR
    membership.save(update_fields=["role"])
    return membership


@transaction.atomic
def demote_moderator(*, actor: User, household: Household, target: User) -> Membership:
    """Turn a moderator back into an ordinary member. The last moderator cannot be demoted."""
    require_can_manage(actor=actor, household=household)
    membership = _require_member(household=household, target=target)
    if membership.role == Role.MODERATOR:
        _ensure_not_last_moderator(membership)
        membership.role = Role.MEMBER
        membership.save(update_fields=["role"])
    return membership


# --- Invitation links ------------------------------------------------------------------------


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hash stored in place of an invitation token."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


@transaction.atomic
def create_invitation(
    *, actor: User, household: Household, now: datetime | None = None
) -> tuple[Invitation, str]:
    """Create a one-time link valid for 24 hours. The raw token is returned once, never stored."""
    require_can_manage(actor=actor, household=household)
    raw_token = secrets.token_urlsafe(TOKEN_BYTES)
    created = _now(now)
    invitation = Invitation.objects.create(
        household=household,
        token_hash=hash_token(raw_token),
        created_by=actor,
        created_at=created,
        expires_at=created + INVITATION_TTL,
    )
    return invitation, raw_token


def _usable_invitation(*, raw_token: str, now: datetime, lock: bool) -> Invitation:
    queryset = Invitation.objects.select_related("household")
    if lock:
        queryset = queryset.select_for_update()
    invitation = queryset.filter(token_hash=hash_token(raw_token)).first()
    if invitation is None:
        raise InvitationUnknownError(_("This invitation link is not valid."))
    if invitation.used_at is not None:
        raise InvitationUsedError(_("This invitation link was already used."))
    if now > invitation.expires_at:
        raise InvitationExpiredError(_("This invitation link has expired."))
    return invitation


def peek_invitation(*, raw_token: str, now: datetime | None = None) -> Invitation:
    """Check that a link can still be used, without using it."""
    return _usable_invitation(raw_token=raw_token, now=_now(now), lock=False)


def _join(*, invitation: Invitation, user: User, now: datetime) -> Membership:
    membership = Membership.objects.create(
        household=invitation.household, user=user, role=Role.MEMBER
    )
    invitation.used_at = now
    invitation.used_by = user
    invitation.save(update_fields=["used_at", "used_by"])
    return membership


@transaction.atomic
def accept_invitation(*, raw_token: str, user: User, now: datetime | None = None) -> Membership:
    """Join a household through a link as a person who already has an account."""
    current = _now(now)
    invitation = _usable_invitation(raw_token=raw_token, now=current, lock=True)
    if get_membership(household=invitation.household, user=user) is not None:
        raise AlreadyMemberError(_("You are already a member of this household."))
    return _join(invitation=invitation, user=user, now=current)


@transaction.atomic
def accept_invitation_as_new_user(
    *,
    raw_token: str,
    email: str,
    display_name: str,
    password: str,
    language: str,
    now: datetime | None = None,
) -> tuple[User, Membership]:
    """Create an account and join the household in one step. Nothing is kept if anything fails."""
    current = _now(now)
    invitation = _usable_invitation(raw_token=raw_token, now=current, lock=True)
    address = email.strip().lower()
    if User.objects.filter(email__iexact=address).exists():
        raise InvalidSignUpError(_("An account with this email already exists. Sign in instead."))
    try:
        validate_password(password, user=User(email=address, display_name=display_name))
    except ValidationError as error:
        raise InvalidSignUpError(
            _("Choose a stronger password: ") + " ".join(error.messages)
        ) from error
    chosen_language = language if language in dict(settings.LANGUAGES) else "en"
    user = User.objects.create_user(
        email=address, display_name=display_name, password=password, language=chosen_language
    )
    membership = _join(invitation=invitation, user=user, now=current)
    return user, membership
