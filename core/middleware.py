"""Middleware shared by every app."""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils import translation

HTTP_PAYLOAD_TOO_LARGE = 413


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
        request.kh_prefetch = request.headers.get("X-KH-Prefetch") == "1"  # type: ignore[attr-defined]
        request.kh_prefetch_on = bool(settings.OFFLINE_PREFETCH)  # type: ignore[attr-defined]
        return self.get_response(request)
