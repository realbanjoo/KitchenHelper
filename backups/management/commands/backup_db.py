"""Write a backup of the database now."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from backups.services import BackupError, run_backup_cycle


class Command(BaseCommand):
    help = "Write a dated backup of the database to the backup folder and remove old ones."

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            backup = run_backup_cycle(now=timezone.now())
        except BackupError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Backup written: {backup}")
