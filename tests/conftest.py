"""Shared test setup."""

from collections.abc import Iterator

import pytest
from django.core.management import call_command


@pytest.fixture(scope="session", autouse=True)
def compiled_translations() -> Iterator[None]:
    """Compile the French message catalogue once so translated text can be tested."""
    call_command("compilemessages", verbosity=0)
    yield
