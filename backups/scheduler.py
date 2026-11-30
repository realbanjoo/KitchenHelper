"""Timing and looping for the nightly backup."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

# After a run, wait a little so a slightly early wake-up can never start a second backup.
PAUSE_AFTER_RUN_SECONDS = 60
# A failed backup is tried once more after this wait (a busy or briefly full disk often recovers).
RETRY_DELAY_SECONDS = 300


def seconds_until_next_run(now: datetime, hour: int, zone: ZoneInfo) -> float:
    """Real seconds from ``now`` until the next ``hour``:00 in ``zone``.

    Exactly at the hour the next run is a day away, so a backup never runs twice. The gap is
    measured in UTC, so clock changes (daylight saving) lengthen or shorten it correctly.
    """
    local = now.astimezone(zone)
    target = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= local:
        target = (local + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return (target.astimezone(UTC) - local.astimezone(UTC)).total_seconds()


def run_schedule(
    *,
    hour: int,
    zone: ZoneInfo,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None],
    backup: Callable[[datetime], object],
    max_cycles: int | None = None,
) -> None:
    """Back up every night. A failed backup is retried once, logged loudly, and never stops us."""

    def attempt() -> bool:
        try:
            backup(clock())
        except Exception:
            logger.exception("nightly backup failed")
            return False
        return True

    cycles = 0
    while max_cycles is None or cycles < max_cycles:
        sleep(seconds_until_next_run(clock(), hour, zone))
        if not attempt():
            sleep(RETRY_DELAY_SECONDS)
            attempt()
        cycles += 1
        sleep(PAUSE_AFTER_RUN_SECONDS)
