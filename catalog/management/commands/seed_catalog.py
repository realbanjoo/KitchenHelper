"""Load the starter catalog (ingredients, then tools) from the configured source."""

import logging
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from catalog.github_source import CatalogFetchError, source_from_settings
from catalog.seeding import seed_catalog

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Add the ingredients and tools from the configured catalog source. Existing entries are "
        "never changed. Problems are reported but do not stop start-up unless --strict is given."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--strict", action="store_true", help="Exit with an error if seeding fails."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        strict = bool(options["strict"])
        try:
            source = source_from_settings()
        except CatalogFetchError as error:
            self._problem(str(error), strict=strict)
            return
        if source is None:
            self.stdout.write("Seeding skipped: no catalog source configured.")
            return
        report = seed_catalog(source)
        for line in report.lines():
            self.stdout.write(line)
        if report.failure:
            self._problem(report.failure, strict=strict)

    def _problem(self, message: str, *, strict: bool) -> None:
        logger.warning("catalog seeding failed")
        if strict:
            raise CommandError(f"Catalog seeding failed: {message}")
        self.stderr.write(f"Catalog seeding failed: {message}")
