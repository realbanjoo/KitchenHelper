"""Tests for the nightly backup timing."""

import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from backups.scheduler import (
    PAUSE_AFTER_RUN_SECONDS,
    RETRY_DELAY_SECONDS,
    run_schedule,
    seconds_until_next_run,
)

pytestmark = pytest.mark.unit

PARIS = ZoneInfo("Europe/Paris")
UTC_ZONE = ZoneInfo("UTC")


def at(*args: int, zone: ZoneInfo = UTC_ZONE) -> datetime:
    return datetime(*args, tzinfo=zone)


def test_before_the_hour_it_waits_until_today() -> None:
    assert seconds_until_next_run(at(2026, 11, 30, 2, 59), 3, UTC_ZONE) == 60


def test_after_the_hour_it_waits_until_tomorrow() -> None:
    assert seconds_until_next_run(at(2026, 11, 30, 3, 1), 3, UTC_ZONE) == 24 * 3600 - 60


def test_exactly_at_the_hour_it_waits_a_full_day_so_it_never_runs_twice() -> None:
    assert seconds_until_next_run(at(2026, 11, 30, 3, 0), 3, UTC_ZONE) == 24 * 3600


def test_the_hour_is_read_in_the_configured_time_zone() -> None:
    # 00:00 UTC is 01:00 in Paris in winter, so 03:00 Paris is two hours away.
    assert seconds_until_next_run(at(2026, 11, 30, 0, 0), 3, PARIS) == 2 * 3600


def test_clocks_going_forward_shorten_the_wait_by_the_lost_hour() -> None:
    # 2027-03-28: Paris jumps from 02:00 to 03:00. From 01:00 local only one real hour remains.
    now = at(2027, 3, 28, 0, 0)  # 01:00 in Paris
    assert seconds_until_next_run(now, 3, PARIS) == 3600


def test_clocks_going_back_lengthen_the_wait_by_the_repeated_hour() -> None:
    # 2026-10-25: Paris repeats 02:00-03:00. From 23:00 local on the 24th, five real hours remain.
    now = at(2026, 10, 24, 21, 0)  # 23:00 in Paris
    assert seconds_until_next_run(now, 3, PARIS) == 5 * 3600


def test_the_wait_is_never_zero_or_negative() -> None:
    for hour in range(24):
        now = datetime(2026, 11, 30, hour, 30, tzinfo=UTC)
        assert seconds_until_next_run(now, 3, PARIS) > 0


def test_a_failed_backup_is_logged_and_the_schedule_carries_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sleeps: list[float] = []
    runs: list[datetime] = []
    fixed = at(2026, 11, 30, 2, 59)

    def backup(now: datetime) -> None:
        runs.append(now)
        if len(runs) == 1:
            raise RuntimeError("disk full")

    with caplog.at_level(logging.ERROR):
        run_schedule(
            hour=3,
            zone=UTC_ZONE,
            clock=lambda: fixed,
            sleep=sleeps.append,
            backup=backup,
            max_cycles=2,
        )
    assert len(runs) == 3  # the failed run, its retry, and the next night
    assert "nightly backup failed" in caplog.text
    assert sleeps == [60, RETRY_DELAY_SECONDS, PAUSE_AFTER_RUN_SECONDS, 60, PAUSE_AFTER_RUN_SECONDS]


def test_each_cycle_waits_for_the_hour_and_then_pauses() -> None:
    sleeps: list[float] = []
    run_schedule(
        hour=3,
        zone=UTC_ZONE,
        clock=lambda: at(2026, 11, 30, 0, 0),
        sleep=sleeps.append,
        backup=lambda now: None,
        max_cycles=1,
    )
    assert sleeps == [3 * 3600, PAUSE_AFTER_RUN_SECONDS]


def test_a_backup_that_fails_twice_is_given_up_for_the_night_but_not_forever(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sleeps: list[float] = []
    attempts: list[datetime] = []

    def always_fails(now: datetime) -> None:
        attempts.append(now)
        raise RuntimeError("disk full")

    with caplog.at_level(logging.ERROR):
        run_schedule(
            hour=3,
            zone=UTC_ZONE,
            clock=lambda: at(2026, 11, 30, 2, 59),
            sleep=sleeps.append,
            backup=always_fails,
            max_cycles=2,
        )
    assert len(attempts) == 4  # one try and one retry, on two nights
    assert caplog.text.count("nightly backup failed") == 4
