"""Load the starter catalog (ingredients, then tools) from the configured source."""

import logging
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from catalog.github_source import (
    CatalogFetchError,
    CatalogSource,
    DirectorySource,
    GitHubSource,
    source_from_settings,
)
from catalog.seeding import seed_catalog

logger = logging.getLogger(__name__)


def _describe(source: CatalogSource) -> str:
    """Where the catalog comes from. Never includes the token."""
    if isinstance(source, GitHubSource):
        folder = f"/{source.path}" if source.path else ""
        return f"GitHub {source.repo}{folder}"
    if isinstance(source, DirectorySource):
        return f"folder {source.root}"
    return "unknown"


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
        self.stdout.write(f"Catalog source: {_describe(source)}")
        report = seed_catalog(source)
        for line in report.lines():
            self.stdout.write(line)
        if report.failure:
            self._problem(report.failure, strict=strict)

    def _problem(self, message: str, *, strict: bool) -> None:
        logger.warning("catalog seeding failed: %s", message)
        if strict:
            raise CommandError(f"Catalog seeding failed: {message}")
        self.stderr.write(f"Catalog seeding failed: {message}")
