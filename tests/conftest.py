"""Shared test setup and fixtures."""

import itertools
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command

DEFAULT_PASSWORD = "correct-horse-battery-staple"  # test placeholder, not a real secret


@pytest.fixture(scope="session", autouse=True)
def compiled_translations() -> Iterator[None]:
    """Compile the French message catalogue once so translated text can be tested."""
    call_command("compilemessages", verbosity=0)
    yield


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Rate limit counters live in the cache; start every test with none."""
    cache.clear()


@pytest.fixture(autouse=True)
def fast_password_hashing(settings: Any) -> None:
    """Use a quick hasher in tests; production keeps Django's strong default."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def default_password() -> str:
    return DEFAULT_PASSWORD


@pytest.fixture
def make_user(db: None) -> Callable[..., Any]:
    """Create users with unique emails; extra keyword arguments set model fields."""
    counter = itertools.count(1)

    def _make(
        email: str | None = None,
        display_name: str = "Test User",
        password: str = DEFAULT_PASSWORD,
        **extra: Any,
    ) -> Any:
        number = next(counter)
        return get_user_model().objects.create_user(
            email=email or f"user{number}@example.org",
            display_name=display_name,
            password=password,
            **extra,
        )

    return _make


@pytest.fixture
def make_admin(make_user: Callable[..., Any]) -> Callable[..., Any]:
    """Create an admin (staff and superuser)."""

    def _make(**extra: Any) -> Any:
        return make_user(is_staff=True, is_superuser=True, **extra)

    return _make
