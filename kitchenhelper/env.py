"""Helpers that read configuration from environment variables.

Errors name the variable that is wrong and never include its value, so a secret
can't leak into logs or tracebacks.
"""

import os

from django.core.exceptions import ImproperlyConfigured

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})


def required(name: str) -> str:
    """Return the variable's value, or fail naming the variable when it is missing or blank."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Missing required environment variable {name}")
    return value


def optional(name: str, default: str = "") -> str:
    """Return the variable's value (stripped), or the default when it is unset."""
    return os.environ.get(name, default).strip()


def flag(name: str, default: bool = False) -> bool:
    """Read a true/false switch (1, true, yes, on are true)."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in _TRUE_VALUES


def integer(
    name: str, default: int, *, minimum: int | None = None, maximum: int | None = None
) -> int:
    """Read a whole number within the optional bounds, or fail without echoing the value."""
    raw = optional(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"Environment variable {name} must be a whole number") from exc
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        if minimum is not None and maximum is not None:
            wanted = f"from {minimum} to {maximum}"
        else:
            wanted = f"at least {minimum}" if minimum is not None else f"at most {maximum}"
        raise ImproperlyConfigured(f"{name} must be {wanted}")
    return value


def csv_list(name: str, default: str = "") -> list[str]:
    """Read a comma separated list, dropping blanks."""
    return [item.strip() for item in optional(name, default).split(",") if item.strip()]


def required_csv_list(name: str) -> list[str]:
    """Read a comma separated list that must contain at least one item."""
    items = csv_list(name)
    if not items:
        raise ImproperlyConfigured(f"Missing required environment variable {name}")
    return items
