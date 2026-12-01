"""Errors raised by planning rules. Their messages are safe to show to users."""

from core.errors import DomainError


class PlanError(DomainError):
    """Base class for plan rule violations."""


class InvalidEntryError(PlanError):
    """The item cannot be planned as entered."""


class EntryNotFoundError(PlanError):
    """The item does not exist in this household (any more)."""


class AlreadyDoneError(PlanError):
    """The item was already cooked, eaten or marked done."""


class LimitReachedError(PlanError):
    """The plan is full."""
