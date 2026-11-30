"""Tests for client IP detection."""

import pytest
from django.test import RequestFactory, override_settings

from core.net import client_ip


@pytest.mark.unit
def test_forwarded_header_is_ignored_when_not_behind_a_proxy() -> None:
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.5", HTTP_X_FORWARDED_FOR="1.2.3.4")
    assert client_ip(request) == "10.0.0.5"


@pytest.mark.unit
@override_settings(BEHIND_PROXY=True)
def test_last_forwarded_address_is_used_behind_a_proxy() -> None:
    request = RequestFactory().get(
        "/", REMOTE_ADDR="172.18.0.2", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9"
    )
    assert client_ip(request) == "203.0.113.9"


@pytest.mark.unit
@override_settings(BEHIND_PROXY=True)
def test_remote_address_is_used_when_the_proxy_sent_no_header() -> None:
    request = RequestFactory().get("/", REMOTE_ADDR="172.18.0.2")
    assert client_ip(request) == "172.18.0.2"


@pytest.mark.unit
def test_missing_remote_address_gives_an_empty_string() -> None:
    request = RequestFactory().get("/")
    request.META.pop("REMOTE_ADDR", None)
    assert client_ip(request) == ""
