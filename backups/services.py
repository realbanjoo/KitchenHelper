"""Database backups for SQLite, using SQLite's own online backup API.

The live database file is never copied directly: while the app is running in WAL mode a plain
file copy can be inconsistent. A backup is written to a temporary file, checked, and only then
given its final name, so a backup folder never holds a half-written or damaged backup.
"""

import contextlib
import logging
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from django.conf import settings

from core.errors import DomainError

logger = logging.getLogger(__name__)

BACKUP_PREFIX = "kitchenhelper-"
BACKUP_SUFFIX = ".sqlite3"
TIMESTAMP_FORMAT = "%Y%m%dT%H%M%SZ"
BACKUP_FILE_MODE = 0o600
BACKUP_DIR_MODE = 0o700
SAFETY_COPY_SUFFIX = ".before-restore"


class BackupError(DomainError):
    """A backup or restore could not be done."""


def sqlite_path_from_settings() -> Path:
    """The live database file, or an error when the app does not use a SQLite file."""
    path = str(settings.BACKUP_DB_PATH)
    if not path:
        raise BackupError(
            "Backups need a SQLite file database. Back up another database with its own tools."
        )
    return Path(path)


def _backup_name(now: datetime) -> str:
    return f"{BACKUP_PREFIX}{now.astimezone(UTC).strftime(TIMESTAMP_FORMAT)}{BACKUP_SUFFIX}"


def _copy_database(source: Path, destination: Path) -> None:
    """Copy a database with the backup API; the result is a self-contained single file."""
    try:
        with closing(sqlite3.connect(source)) as source_connection:
            with closing(sqlite3.connect(destination)) as destination_connection:
                source_connection.backup(destination_connection)
                destination_connection.execute("PRAGMA journal_mode=DELETE")
    except sqlite3.Error as error:
        raise BackupError(f"Could not copy the database: {error}") from error


def check_integrity(path: Path) -> None:
    """Raise unless SQLite reports the file as a healthy database."""
    if not path.is_file():
        raise BackupError(f"Backup file not found: {path}")
    try:
        with closing(sqlite3.connect(path)) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchall()
    except sqlite3.Error as error:
        raise BackupError(f"The file is not a usable database: {error}") from error
    if result != [("ok",)]:
        raise BackupError("The database file failed SQLite's integrity check.")


def create_backup(db_path: Path, backup_dir: Path, now: datetime) -> Path:
    """Write a checked, dated, owner-only copy of the database and return its path."""
    if not db_path.is_file():
        # Opening a missing file would silently create an empty database and "back it up".
        raise BackupError(f"The database file was not found: {db_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(backup_dir, BACKUP_DIR_MODE)
    name = _backup_name(now)
    final = backup_dir / name
    if final.exists():
        raise BackupError(f"A backup named {name} already exists.")
    partial = backup_dir / f".{name}.partial"
    try:
        _copy_database(db_path, partial)
        check_integrity(partial)
        os.chmod(partial, BACKUP_FILE_MODE)
        partial.replace(final)
    finally:
        partial.unlink(missing_ok=True)
    logger.info("backup written", extra={"backup": name})
    return final


def list_backups(backup_dir: Path) -> list[Path]:
    """Backups in the folder, oldest first (their names sort by time)."""
    return sorted(backup_dir.glob(f"{BACKUP_PREFIX}*{BACKUP_SUFFIX}"))


def newest_backup_age(backup_dir: Path, now: datetime) -> timedelta | None:
    """How old the newest backup is, read from its name (copying a file keeps the name).

    None when there is no backup, or the newest name has no readable time.
    """
    backups = list_backups(backup_dir) if backup_dir.is_dir() else []
    if not backups:
        return None
    stamp = backups[-1].name.removeprefix(BACKUP_PREFIX).removesuffix(BACKUP_SUFFIX)
    try:
        taken = datetime.strptime(stamp, TIMESTAMP_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None
    return now - taken


def prune_backups(backup_dir: Path, keep: int) -> list[Path]:
    """Delete all but the newest ``keep`` backups; return what was deleted."""
    if keep < 1:
        raise ValueError("keep must be at least 1")
    backups = list_backups(backup_dir)
    doomed = backups[: max(len(backups) - keep, 0)]
    for path in doomed:
        path.unlink()
    return doomed


def restore_backup(backup_file: Path, db_path: Path) -> Path:
    """Replace the live database with a checked backup. Stop the app before calling this.

    The previous database is kept next to it as ``<name>.before-restore``.
    """
    check_integrity(backup_file)
    if db_path.exists():
        safety_copy = db_path.with_name(db_path.name + SAFETY_COPY_SUFFIX)
        _copy_database(db_path, safety_copy)
        os.chmod(safety_copy, BACKUP_FILE_MODE)  # it holds every password hash
    for sidecar in ("-wal", "-shm"):
        db_path.with_name(db_path.name + sidecar).unlink(missing_ok=True)
    staging = db_path.with_name(db_path.name + ".restoring")
    try:
        shutil.copyfile(backup_file, staging)
        os.chmod(staging, BACKUP_FILE_MODE)
        staging.replace(db_path)
    finally:
        staging.unlink(missing_ok=True)
    logger.info("backup restored", extra={"backup": backup_file.name})
    return db_path


def run_backup_cycle(*, now: datetime) -> Path:
    """Back up the configured database, then remove backups beyond the number to keep."""
    folder = Path(settings.BACKUP_DIR)
    backup = create_backup(sqlite_path_from_settings(), folder, now)
    prune_backups(folder, keep=int(settings.BACKUP_KEEP))
    return backup
