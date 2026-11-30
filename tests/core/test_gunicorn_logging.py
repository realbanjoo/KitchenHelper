"""Tests for hiding secret URL parts in gunicorn's access log."""

import pytest
from gunicorn.glogging import Logger

from core.gunicorn_logging import HIDDEN, RedactingLogger, redact

pytestmark = pytest.mark.unit

TOKEN = "q3Zl8Xk1u0vA7mN2pR9sT4wY6bC5dE8fG1hJ3kL5nM7"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"GET /join/{TOKEN}/ HTTP/1.1", f"GET /join/{HIDDEN}/ HTTP/1.1"),
        (f"/join/{TOKEN}", f"/join/{HIDDEN}"),
        (
            f"POST /accounts/password/reset/MQ/{TOKEN}/ HTTP/1.1",
            f"POST /accounts/password/reset/{HIDDEN}/ HTTP/1.1",
        ),
        (
            f"https://kitchen.example.org/join/{TOKEN}/",
            f"https://kitchen.example.org/join/{HIDDEN}/",
        ),
    ],
)
def test_secret_parts_of_addresses_are_hidden(text: str, expected: str) -> None:
    assert redact(text) == expected
    assert TOKEN not in redact(text)


@pytest.mark.parametrize("text", ["GET /households/ HTTP/1.1", "/healthz", "GET /h/abc/invite/"])
def test_ordinary_addresses_are_left_alone(text: str) -> None:
    assert redact(text) == text


def test_the_logger_is_a_gunicorn_logger_that_redacts_request_fields() -> None:
    assert issubclass(RedactingLogger, Logger)
    assert "atoms" in RedactingLogger.__dict__
