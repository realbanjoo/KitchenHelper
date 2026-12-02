"""The time of an action. A change made offline and sent later is dated when it was made."""

from contextvars import ContextVar, Token
from datetime import UTC, datetime, timedelta

from django.utils import timezone

MAX_AGE = timedelta(days=14)
MAX_DIGITS = 14  # milliseconds since 1970 fit in 13 digits until the year 2286

_occurred: ContextVar[datetime | None] = ContextVar("kh_occurred_at", default=None)


def parse_occurred_at(raw: str) -> datetime | None:
    """The time a phone says an action happened (milliseconds since 1970), if believable.

    Only a moment in the last 14 days is accepted; the future and anything older or unreadable is
    ignored (the action is then dated when it is sent).
    """
    value = raw.strip()
    if not value.isascii() or not value.isdigit() or len(value) > MAX_DIGITS:
        return None
    try:
        moment = datetime.fromtimestamp(int(value) / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None
    now = timezone.now()
    return moment if now - MAX_AGE <= moment <= now else None


def set_occurred_at(moment: datetime | None) -> Token[datetime | None]:
    return _occurred.set(moment)


def reset_occurred_at(token: Token[datetime | None]) -> None:
    _occurred.reset(token)


def action_time() -> datetime:
    """When the action being handled happened: the phone's time if given, else now."""
    return _occurred.get() or timezone.now()
