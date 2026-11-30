"""Run the nightly backup: sleep until the configured hour, back up, repeat."""

import logging
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from backups.scheduler import run_schedule
from backups.services import BackupError, run_backup_cycle

logger = logging.getLogger(__name__)


def _backup_now(now: datetime) -> None:
    backup = run_backup_cycle(now=now)
    logger.info("nightly backup written", extra={"backup": backup.name})


class Command(BaseCommand):
    help = "Back up the database every night at KH_BACKUP_HOUR (in KH_TIME_ZONE)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--once", action="store_true", help="Write one backup now and stop (no schedule)."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["once"]:
            try:
                backup = run_backup_cycle(now=timezone.now())
            except BackupError as error:
                raise CommandError(str(error)) from error
            self.stdout.write(f"Backup written: {backup}")
            return
        hour = int(settings.BACKUP_HOUR)
        logger.info("backup scheduler started", extra={"hour": hour, "zone": settings.TIME_ZONE})
        run_schedule(
            hour=hour,
            zone=ZoneInfo(settings.TIME_ZONE),
            clock=timezone.now,
            sleep=time.sleep,
            backup=_backup_now,
        )
