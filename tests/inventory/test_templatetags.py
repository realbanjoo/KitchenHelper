"""Tests for how expiry is worded on the stock page."""

import pytest
from django.utils import translation

from inventory.defaults import ExpiryStatus
from inventory.templatetags.inventory_ui import expiry_text

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("state", "days", "english"),
    [
        ("expired", -1, "expired 1 day ago"),
        ("expired", -9, "expired 9 days ago"),
        ("soon", 0, "expires today"),
        ("soon", 1, "expires tomorrow"),
        ("soon", 3, "expires in 3 days"),
        ("ok", 40, "expires in 40 days"),
        ("none", None, ""),
    ],
)
def test_expiry_is_worded_in_plain_english(state: str, days: int | None, english: str) -> None:
    with translation.override("en"):
        assert expiry_text(ExpiryStatus(state, days)) == english  # type: ignore[arg-type]


def test_expiry_is_worded_in_french() -> None:
    with translation.override("fr"):
        assert expiry_text(ExpiryStatus("soon", 1)) == "périme demain"
        assert expiry_text(ExpiryStatus("expired", -2)) == "périmé depuis 2 jours"
