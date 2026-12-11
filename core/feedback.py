"""Tell the person a change was refused, and tell the replay guard it must not keep the id."""

from django.contrib import messages
from django.http import HttpRequest


def refuse(request: HttpRequest, message: str, *, warning: bool = False) -> None:
    """Show a refusal on the next page and mark the request as not applied.

    A refusal usually redirects like a success does, so the status code cannot tell them apart.
    ``ProcessedRequestMiddleware`` reads the mark and forgets the request id, so the same change
    can be sent again once the cause is fixed.
    """
    request.kh_refused = True  # type: ignore[attr-defined]  # attribute added to the request by this app
    (messages.warning if warning else messages.error)(request, message)
