"""Replace the database with a backup. Run it with the web and backup services stopped."""

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from backups.services import (
    SAFETY_COPY_SUFFIX,
    BackupError,
    restore_backup,
    sqlite_path_from_settings,
)


class Command(BaseCommand):
    help = (
        "Replace the current database with a backup file. The current database is kept as "
        "<name>.before-restore. Stop the web and backup services first."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", required=True, help="The backup file to restore.")
        parser.add_argument(
            "--yes", action="store_true", help="Confirm that the current database is replaced."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["yes"]:
            raise CommandError(
                "Restoring replaces the current database. Stop the web and backup services "
                "first, then run this command again with --yes."
            )
        try:
            db_path = sqlite_path_from_settings()
            restore_backup(Path(options["file"]), db_path)
        except BackupError as error:
            raise CommandError(str(error)) from error
        message = f"Restored {options['file']} into {db_path}."
        safety_copy = db_path.with_name(db_path.name + SAFETY_COPY_SUFFIX)
        if safety_copy.exists():
            message += f" The previous database was kept as {safety_copy.name}."
        self.stdout.write(message)
