"""Network helpers."""

from django.conf import settings
from django.http import HttpRequest


def client_ip(request: HttpRequest) -> str:
    """Return the client's address.

    ``X-Forwarded-For`` is only trusted when the app runs behind our own proxy
    (``KH_BEHIND_PROXY``). Then the last entry is the one our proxy appended, so
    anything a client put in front of it is ignored.
    """
    if settings.BEHIND_PROXY:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return str(forwarded.split(",")[-1].strip())
    return str(request.META.get("REMOTE_ADDR", ""))
