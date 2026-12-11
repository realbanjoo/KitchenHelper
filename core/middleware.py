"""Middleware shared by every app."""

import secrets
import uuid
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme

from core import clock

HTTP_PAYLOAD_TOO_LARGE = 413
PURGE_ONE_IN = 50


class RequestSizeLimitMiddleware:
    """Refuse oversized request bodies before Django reads them.

    Django parses uploads before any view or sign-in check runs, so without this a visitor could
    make the server write a huge body to disk. Real uploads (catalog CSV files) are far smaller.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        declared = request.META.get("CONTENT_LENGTH", "")
        if declared.isdigit() and int(declared) > settings.MAX_REQUEST_BYTES:
            return HttpResponse("Request too large.", status=HTTP_PAYLOAD_TOO_LARGE)
        return self.get_response(request)


class UserLanguageMiddleware:
    """Use a signed-in user's saved language when the browser has no language cookie yet."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and settings.LANGUAGE_COOKIE_NAME not in request.COOKIES
        ):
            language = getattr(user, "language", "")
            if language in dict(settings.LANGUAGES):
                translation.activate(language)
                request.LANGUAGE_CODE = language
        return self.get_response(request)


class PrefetchMiddleware:
    """Mark requests that the app makes in the background to keep pages ready offline.

    Such a request must not use up the flash messages meant for the next page the person opens.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request.kh_prefetch = request.headers.get("X-KH-Prefetch") == "1"  # type: ignore[attr-defined]  # attribute added to the request by this app
        request.kh_prefetch_on = bool(settings.OFFLINE_PREFETCH)  # type: ignore[attr-defined]  # attribute added to the request by this app
        return self.get_response(request)


class ProcessedRequestMiddleware:
    """Apply a change once, however many times the phone sends it.

    A form can carry ``kh_request_id``. The first time a signed-in person sends an id, the request
    runs and the id is kept, but only when the request worked: it redirected and did not report a
    refusal through ``core.feedback.refuse``. A second request with the same id is answered
    "already done" without running. A request that failed (a refusal, a form with errors, a
    server error) leaves nothing behind, so it can be sent again.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    @staticmethod
    def _request_id(request: HttpRequest) -> uuid.UUID | None:
        try:
            return uuid.UUID(str(request.POST.get("kh_request_id", "")))
        except ValueError:
            return None

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        if request.method != "POST" or user is None or not user.is_authenticated:
            return self.get_response(request)
        # Only a change the phone sends later (a replay) is dated from the phone's clock.
        replay = bool(request.headers.get("X-KH-Replay"))
        raw = request.POST.get("kh_occurred_at", "") if replay else ""
        token = clock.set_occurred_at(clock.parse_occurred_at(raw))
        try:
            return self._run(request, user)
        finally:
            clock.reset_occurred_at(token)

    def _run(self, request: HttpRequest, user: Any) -> HttpResponse:
        from core.models import ProcessedRequest, purge_old_requests

        request_id = self._request_id(request)
        if request_id is None:
            return self.get_response(request)
        with transaction.atomic():
            _, new = ProcessedRequest.objects.get_or_create(user=user, request_id=request_id)
            if not new:
                return self._already_done(request)
            response = self.get_response(request)
            if getattr(request, "kh_refused", False) or not 300 <= response.status_code < 400:
                transaction.set_rollback(True)
        if secrets.randbelow(PURGE_ONE_IN) == 0:
            purge_old_requests()
        return response

    @staticmethod
    def _already_done(request: HttpRequest) -> HttpResponse:
        if request.headers.get("X-KH-Replay"):  # the phone reads this answer itself
            return HttpResponse("Already done.", status=200, headers={"X-KH-Duplicate": "1"})
        target = str(request.POST.get("kh_next", ""))
        if not url_has_allowed_host_and_scheme(target, allowed_hosts=None) or target.startswith(
            "//"
        ):
            target = "/"
        return _see_other(target)


def _see_other(target: str) -> HttpResponse:
    response = HttpResponse(status=303)
    response["Location"] = target
    response["X-KH-Duplicate"] = "1"
    return response
