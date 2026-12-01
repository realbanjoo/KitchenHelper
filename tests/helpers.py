"""Helpers shared by test modules."""

from collections.abc import Callable
from typing import Any

from django.urls import reverse


def household_url(name: str, household: Any, **kwargs: Any) -> str:
    """The address of a household page: ``household_url("recipes:list", household)``."""
    return reverse(name, kwargs={"household_id": household.pk, **kwargs})


def app_urls(namespace: str) -> Callable[..., str]:
    """``url("list", household)`` for one app: ``url = app_urls("recipes")``."""

    def url(name: str, household: Any, **kwargs: Any) -> str:
        return household_url(f"{namespace}:{name}", household, **kwargs)

    return url
