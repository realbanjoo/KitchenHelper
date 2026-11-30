"""Errors raised by inventory rules. Their messages are safe to show to users."""

from core.errors import DomainError


class InventoryError(DomainError):
    """Base class for inventory rule violations."""


class InvalidQuantityError(InventoryError):
    """The amount or level cannot be used for this item."""


class NotEnoughStockError(InventoryError):
    """More was used than the stock line holds."""


class AlwaysAvailableError(InventoryError):
    """Always-available ingredients (like water) are never kept in stock."""


class DuplicateNameError(InventoryError):
    """The household already has something with this name."""


class ItemNotFoundError(InventoryError):
    """The stock line does not exist in this household (any more)."""


class AlreadyOutError(InventoryError):
    """A level item that is already out cannot go down any further."""


class LimitReachedError(InventoryError):
    """The household holds as much of this as is allowed."""
