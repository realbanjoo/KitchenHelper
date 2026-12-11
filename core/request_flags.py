"""Typed access to the flags this app sets on the request."""

from typing import cast

from django.http import HttpRequest


class FlaggedRequest(HttpRequest):
    """An ``HttpRequest`` with the attributes the middleware and ``refuse`` add."""

    kh_prefetch: bool
    kh_prefetch_on: bool
    kh_refused: bool


def flagged(request: HttpRequest) -> FlaggedRequest:
    """The same request, typed so the flags can be set and read."""
    return cast("FlaggedRequest", request)
