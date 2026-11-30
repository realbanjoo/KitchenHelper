"""Errors shared by every app."""


class DomainError(Exception):
    """A business rule was broken; the message is safe to show to a user."""
