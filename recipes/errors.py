"""Errors raised by recipe rules. Their messages are safe to show to users."""

from core.errors import DomainError


class RecipeError(DomainError):
    """Base class for recipe rule violations."""


class InvalidRecipeError(RecipeError):
    """Something in the recipe cannot be used (an amount, a name, a step)."""


class UnknownIngredientError(RecipeError):
    """A typed ingredient or tool name matches nothing the household can use."""


class LimitReachedError(RecipeError):
    """The household or the recipe holds as much of this as is allowed."""


class RecipeNotFoundError(RecipeError):
    """The recipe does not exist for this household (any more)."""
