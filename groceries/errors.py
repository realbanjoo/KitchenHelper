"""Errors raised by grocery rules. Their messages are safe to show to users."""

from core.errors import DomainError


class GroceryError(DomainError):
    """Base class for grocery rule violations."""


class InvalidShoppingError(GroceryError):
    """The shopping cannot be recorded as entered."""


class StaleListError(GroceryError):
    """The list changed since the form was built: a line is no longer on it."""


class InvalidManualItemError(GroceryError):
    """A hand-written grocery item cannot be saved as entered."""
