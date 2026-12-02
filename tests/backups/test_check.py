"""Tests for the stale backup check."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from backups.services import BACKUP_PREFIX, BACKUP_SUFFIX, TIMESTAMP_FORMAT, newest_backup_age

pytestmark = pytest.mark.integration
NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


def backup_at(folder: Path, when: datetime) -> Path:
    path = folder / f"{BACKUP_PREFIX}{when.strftime(TIMESTAMP_FORMAT)}{BACKUP_SUFFIX}"
    path.write_bytes(b"x")
    return path


def test_the_age_comes_from_the_file_name_not_the_file_time(tmp_path: Path) -> None:
    backup_at(tmp_path, NOW - timedelta(hours=5))  # file time is "now"
    assert newest_backup_age(tmp_path, NOW) == timedelta(hours=5)


def test_the_newest_backup_counts(tmp_path: Path) -> None:
    backup_at(tmp_path, NOW - timedelta(days=3))
    backup_at(tmp_path, NOW - timedelta(hours=2))
    assert newest_backup_age(tmp_path, NOW) == timedelta(hours=2)


def test_no_backups_means_no_age(tmp_path: Path) -> None:
    assert newest_backup_age(tmp_path, NOW) is None
    assert newest_backup_age(tmp_path / "missing", NOW) is None


def test_check_backup_passes_when_recent(tmp_path: Path, settings: Any) -> None:
    settings.BACKUP_DIR = tmp_path
    backup_at(tmp_path, datetime.now(UTC) - timedelta(hours=3))
    call_command("check_backup")


@pytest.mark.parametrize("hours", [None, 40])
def test_check_backup_fails_when_old_or_missing(
    tmp_path: Path, settings: Any, hours: int | None
) -> None:
    settings.BACKUP_DIR = tmp_path
    if hours:
        backup_at(tmp_path, datetime.now(UTC) - timedelta(hours=hours))
    with pytest.raises(CommandError):
        call_command("check_backup")
