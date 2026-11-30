"""Errors raised by household rules. Their messages are safe to show to users."""

from core.errors import DomainError


class HouseholdError(DomainError):
    """Base class for household rule violations."""


class PermissionDeniedError(HouseholdError):
    """The person is not allowed to do this in this household."""


class NotAMemberError(HouseholdError):
    """The person is not a member of the household."""


class AlreadyMemberError(HouseholdError):
    """The person is already a member of the household."""


class LastModeratorError(HouseholdError):
    """A household must always keep at least one moderator."""


class InvalidSignUpError(HouseholdError, ValueError):
    """The sign-up details (email or password) cannot be used."""


class InvitationError(HouseholdError):
    """The invitation link cannot be used."""


class InvitationUnknownError(InvitationError):
    """No invitation matches this link."""


class InvitationExpiredError(InvitationError):
    """The invitation is older than 24 hours."""


class InvitationUsedError(InvitationError):
    """The invitation was already used."""
