"""Key and rate helpers for django-ratelimit.

Limits come from settings at request time, so they can be changed without code changes.
"""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest

from core.net import client_ip


def ip_key(group: str, request: HttpRequest) -> str:
    """Count requests per client address."""
    return client_ip(request)


def login_email_key(group: str, request: HttpRequest) -> str:
    """Count sign-in attempts per submitted email address, ignoring letter case."""
    return str(request.POST.get("username", "")).strip().lower()


def reset_email_key(group: str, request: HttpRequest) -> str:
    """Count password reset requests per submitted email address, ignoring letter case."""
    return str(request.POST.get("email", "")).strip().lower()


def rate_from_setting(name: str) -> Callable[[str, HttpRequest], str]:
    """Return a rate callable that reads the named setting, such as ``"5/15m"``."""

    def rate(group: str, request: HttpRequest) -> str:
        return str(getattr(settings, name))

    return rate
