"""Fail when the newest backup is missing or too old (used as the backup container's check)."""

from datetime import timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from backups.services import newest_backup_age


class Command(BaseCommand):
    help = "Exit with an error when the newest backup is older than KH_BACKUP_MAX_AGE_HOURS."

    def handle(self, *args: Any, **options: Any) -> None:
        limit = timedelta(hours=int(settings.BACKUP_MAX_AGE_HOURS))
        age = newest_backup_age(Path(settings.BACKUP_DIR), timezone.now())
        if age is None:
            raise CommandError("There is no backup yet.")
        if age > limit:
            hours = int(age.total_seconds() // 3600)
            raise CommandError(f"The newest backup is {hours} hours old.")
        self.stdout.write(f"Newest backup is {int(age.total_seconds() // 3600)} hours old.")
