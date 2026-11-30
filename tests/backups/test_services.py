"""Tests for database backup, pruning and restore."""

import sqlite3
import stat
import threading
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from backups.services import (
    BackupError,
    check_integrity,
    create_backup,
    list_backups,
    prune_backups,
    restore_backup,
    sqlite_path_from_settings,
)

pytestmark = pytest.mark.unit

NOW = datetime(2026, 11, 30, 3, 0, 5, tzinfo=UTC)


def make_db(path: Path, names: tuple[str, ...] = ("flour", "rice")) -> Path:
    """Create a small SQLite database in WAL mode, like the app's."""
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE item (name TEXT)")
        connection.executemany("INSERT INTO item VALUES (?)", [(name,) for name in names])
        connection.commit()
    return path


def names_in(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as connection:
        return [row[0] for row in connection.execute("SELECT name FROM item ORDER BY rowid")]


def test_a_backup_is_a_dated_copy_only_the_owner_can_read(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    backup = create_backup(db, tmp_path / "backups", NOW)
    assert backup.name == "kitchenhelper-20261130T030005Z.sqlite3"
    assert names_in(backup) == ["flour", "rice"]
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert names_in(db) == ["flour", "rice"]  # the live database is untouched


def test_a_backup_made_while_the_app_is_writing_is_still_consistent(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    stop = threading.Event()

    def keep_writing() -> None:
        with closing(sqlite3.connect(db, timeout=10)) as connection:
            counter = 0
            while not stop.is_set():
                connection.execute("INSERT INTO item VALUES (?)", (f"extra{counter}",))
                connection.commit()
                counter += 1

    writer = threading.Thread(target=keep_writing)
    writer.start()
    try:
        backup = create_backup(db, tmp_path / "backups", NOW)
    finally:
        stop.set()
        writer.join()
    check_integrity(backup)
    assert names_in(backup)[:2] == ["flour", "rice"]


def test_no_partial_file_is_left_behind_when_the_source_is_not_a_database(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "db.sqlite3"
    broken.write_bytes(b"this is not a database at all" * 50)
    with pytest.raises(BackupError):
        create_backup(broken, tmp_path / "backups", NOW)
    assert list((tmp_path / "backups").iterdir()) == []


def test_two_backups_in_the_same_second_do_not_overwrite_each_other(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    create_backup(db, tmp_path / "backups", NOW)
    with pytest.raises(BackupError, match="already exists"):
        create_backup(db, tmp_path / "backups", NOW)


def test_pruning_keeps_the_newest_backups_and_ignores_other_files(tmp_path: Path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()
    for day in range(1, 6):
        (folder / f"kitchenhelper-2026110{day}T030000Z.sqlite3").write_bytes(b"x")
    (folder / "notes.txt").write_text("keep me")
    deleted = prune_backups(folder, keep=3)
    assert [path.name for path in deleted] == [
        "kitchenhelper-20261101T030000Z.sqlite3",
        "kitchenhelper-20261102T030000Z.sqlite3",
    ]
    assert [path.name for path in list_backups(folder)] == [
        "kitchenhelper-20261103T030000Z.sqlite3",
        "kitchenhelper-20261104T030000Z.sqlite3",
        "kitchenhelper-20261105T030000Z.sqlite3",
    ]
    assert (folder / "notes.txt").exists()


def test_pruning_never_keeps_fewer_than_one(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="keep"):
        prune_backups(tmp_path, keep=0)


def test_restoring_brings_back_the_earlier_state_and_keeps_a_safety_copy(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    backup = create_backup(db, tmp_path / "backups", NOW)
    with closing(sqlite3.connect(db)) as connection:
        connection.execute("INSERT INTO item VALUES ('later')")
        connection.commit()
    restore_backup(backup, db)
    assert names_in(db) == ["flour", "rice"]
    assert names_in(tmp_path / "db.sqlite3.before-restore") == ["flour", "rice", "later"]


def test_restoring_removes_stale_wal_and_shm_files(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    backup = create_backup(db, tmp_path / "backups", NOW)
    (tmp_path / "db.sqlite3-wal").write_bytes(b"stale")
    (tmp_path / "db.sqlite3-shm").write_bytes(b"stale")
    restore_backup(backup, db)
    assert not (tmp_path / "db.sqlite3-wal").exists()
    assert not (tmp_path / "db.sqlite3-shm").exists()
    assert names_in(db) == ["flour", "rice"]


def test_restoring_onto_a_machine_with_no_database_yet_works(tmp_path: Path) -> None:
    backup = create_backup(make_db(tmp_path / "old.sqlite3"), tmp_path / "backups", NOW)
    fresh = tmp_path / "newvm" / "db.sqlite3"
    fresh.parent.mkdir()
    restore_backup(backup, fresh)
    assert names_in(fresh) == ["flour", "rice"]


def test_a_corrupt_backup_is_refused_and_the_live_database_is_untouched(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    corrupt = tmp_path / "backups" / "kitchenhelper-20261130T030005Z.sqlite3"
    corrupt.parent.mkdir()
    corrupt.write_bytes(b"garbage" * 100)
    with pytest.raises(BackupError):
        restore_backup(corrupt, db)
    assert names_in(db) == ["flour", "rice"]
    assert not (tmp_path / "db.sqlite3.before-restore").exists()


def test_a_missing_backup_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="not found"):
        restore_backup(tmp_path / "nope.sqlite3", tmp_path / "db.sqlite3")


def test_backups_need_a_sqlite_file_database(settings: object) -> None:
    settings.BACKUP_DB_PATH = ""  # type: ignore[attr-defined]
    with pytest.raises(BackupError, match="SQLite"):
        sqlite_path_from_settings()
    settings.BACKUP_DB_PATH = "/data/db.sqlite3"  # type: ignore[attr-defined]
    assert sqlite_path_from_settings() == Path("/data/db.sqlite3")


def test_a_missing_database_is_reported_and_not_created_by_the_backup(tmp_path: Path) -> None:
    missing = tmp_path / "wrong-folder" / "db.sqlite3"
    with pytest.raises(BackupError, match="not found"):
        create_backup(missing, tmp_path / "backups", NOW)
    assert not missing.exists()
    assert not (tmp_path / "backups").exists()


def test_the_restored_database_and_the_safety_copy_are_owner_only(tmp_path: Path) -> None:
    db = make_db(tmp_path / "db.sqlite3")
    backup = create_backup(db, tmp_path / "backups", NOW)
    db.chmod(0o644)
    restore_backup(backup, db)
    assert stat.S_IMODE(db.stat().st_mode) == 0o600
    safety = tmp_path / "db.sqlite3.before-restore"
    assert stat.S_IMODE(safety.stat().st_mode) == 0o600
