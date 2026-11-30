"""Middleware that holds users on the password change page until they have chosen a password."""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

# URL names a user may still reach while a password change is required.
ALLOWED_URL_NAMES = (
    "accounts:password_change",
    "accounts:logout",
    "core:set_language",
    "core:healthz",
    "core:manifest",
    "core:service_worker",
)


class ForcePasswordChangeMiddleware:
    """Send signed-in users whose password must change to the change page, everywhere."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and getattr(user, "must_change_password", False)
            and not self._is_allowed(request.path)
        ):
            return redirect("accounts:password_change")
        return self.get_response(request)

    @staticmethod
    def _is_allowed(path: str) -> bool:
        static_prefix = "/" + settings.STATIC_URL.lstrip("/")
        if path.startswith(static_prefix):
            return True
        return path in {reverse(name) for name in ALLOWED_URL_NAMES}
