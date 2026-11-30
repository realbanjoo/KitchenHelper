"""Tests for the request size limit."""

import pytest
from django.test import Client, RequestFactory, override_settings

from core.middleware import HTTP_PAYLOAD_TOO_LARGE, RequestSizeLimitMiddleware

pytestmark = pytest.mark.unit


def test_a_body_larger_than_the_limit_is_refused_before_it_is_read() -> None:
    called: list[bool] = []

    def view(request: object) -> object:
        called.append(True)
        raise AssertionError("the view must not run")

    middleware = RequestSizeLimitMiddleware(view)  # type: ignore[arg-type]
    request = RequestFactory().post("/accounts/login/", CONTENT_LENGTH="99999999")
    response = middleware(request)
    assert response.status_code == HTTP_PAYLOAD_TOO_LARGE
    assert called == []


@pytest.mark.integration
@pytest.mark.django_db
@override_settings(MAX_REQUEST_BYTES=100)
def test_a_big_upload_gets_a_413_and_a_small_request_is_served(client: Client) -> None:
    big = client.post("/accounts/login/", {"username": "a" * 500, "password": "b"})
    assert big.status_code == HTTP_PAYLOAD_TOO_LARGE
    assert client.get("/healthz").status_code != HTTP_PAYLOAD_TOO_LARGE


def test_a_missing_or_odd_content_length_is_not_refused() -> None:
    middleware = RequestSizeLimitMiddleware(lambda request: "served")  # type: ignore[arg-type,return-value]
    for value in ("", "abc"):
        request = RequestFactory().get("/", CONTENT_LENGTH=value)
        assert middleware(request) == "served"
