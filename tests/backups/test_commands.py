"""Tests for the backup_db, restore_db and backup_scheduler commands."""

import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command

pytestmark = pytest.mark.integration


@pytest.fixture
def live_db(settings: Any, tmp_path: Path) -> Path:
    db = tmp_path / "db.sqlite3"
    with closing(sqlite3.connect(db)) as connection:
        connection.execute("CREATE TABLE item (name TEXT)")
        connection.execute("INSERT INTO item VALUES ('flour')")
        connection.commit()
    settings.BACKUP_DB_PATH = str(db)
    settings.BACKUP_DIR = tmp_path / "backups"
    settings.BACKUP_KEEP = 14
    return db


def run(name: str, *args: str) -> str:
    out = StringIO()
    call_command(name, *args, stdout=out, stderr=out)
    return out.getvalue()


def test_backup_db_writes_a_backup_and_prints_where(live_db: Path, settings: Any) -> None:
    output = run("backup_db")
    files = list(settings.BACKUP_DIR.glob("kitchenhelper-*.sqlite3"))
    assert len(files) == 1
    assert str(files[0]) in output


def test_backup_db_prunes_old_backups(live_db: Path, settings: Any) -> None:
    settings.BACKUP_DIR.mkdir()
    for day in range(1, 4):
        (settings.BACKUP_DIR / f"kitchenhelper-2020010{day}T030000Z.sqlite3").write_bytes(b"x")
    settings.BACKUP_KEEP = 2
    run("backup_db")
    remaining = sorted(path.name for path in settings.BACKUP_DIR.glob("kitchenhelper-*.sqlite3"))
    assert len(remaining) == 2
    assert remaining[0] == "kitchenhelper-20200103T030000Z.sqlite3"


def test_backup_db_explains_when_the_database_is_not_sqlite(settings: Any) -> None:
    settings.BACKUP_DB_PATH = ""
    with pytest.raises(CommandError, match="SQLite"):
        run("backup_db")


def test_restore_db_refuses_to_run_without_confirmation(live_db: Path, settings: Any) -> None:
    run("backup_db")
    backup = next(settings.BACKUP_DIR.glob("kitchenhelper-*.sqlite3"))
    with pytest.raises(CommandError, match="--yes"):
        run("restore_db", "--file", str(backup))


def test_restore_db_puts_the_backup_back(live_db: Path, settings: Any) -> None:
    run("backup_db")
    backup = next(settings.BACKUP_DIR.glob("kitchenhelper-*.sqlite3"))
    with closing(sqlite3.connect(live_db)) as connection:
        connection.execute("INSERT INTO item VALUES ('later')")
        connection.commit()
    output = run("restore_db", "--file", str(backup), "--yes")
    assert "Restored" in output
    with closing(sqlite3.connect(live_db)) as connection:
        assert [row[0] for row in connection.execute("SELECT name FROM item")] == ["flour"]


def test_restore_db_reports_a_corrupt_file(live_db: Path, tmp_path: Path) -> None:
    broken = tmp_path / "broken.sqlite3"
    broken.write_bytes(b"garbage" * 100)
    with pytest.raises(CommandError):
        run("restore_db", "--file", str(broken), "--yes")


def test_the_scheduler_can_run_one_backup_and_stop(live_db: Path, settings: Any) -> None:
    output = run("backup_scheduler", "--once")
    assert len(list(settings.BACKUP_DIR.glob("kitchenhelper-*.sqlite3"))) == 1
    assert "Backup written" in output
