"""Seed the catalog from CSV files: add what is new, never overwrite what is there."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from django.utils.translation import gettext as _

from catalog.csv_io import CatalogFileError, RowError, parse_ingredients, parse_tools
from catalog.github_source import CatalogFetchError, CatalogSource
from catalog.services import apply_ingredients, apply_tools

logger = logging.getLogger(__name__)

MAX_ERRORS_SHOWN = 5


@dataclass(frozen=True)
class DatasetReport:
    """The outcome for one file."""

    name: str
    added: int
    existing: int
    invalid: tuple[RowError, ...]


@dataclass(frozen=True)
class SeedReport:
    """The outcome of a seeding run; ``failure`` is set when a file could not be used."""

    datasets: tuple[DatasetReport, ...]
    failure: str | None

    def lines(self) -> list[str]:
        """Human-readable lines for the command output and the admin message."""
        lines: list[str] = []
        for dataset in self.datasets:
            lines.append(
                _("%(name)s: %(added)d added, %(existing)d already there, %(invalid)d invalid rows")
                % {
                    "name": dataset.name,
                    "added": dataset.added,
                    "existing": dataset.existing,
                    "invalid": len(dataset.invalid),
                }
            )
            lines.extend(
                _("  line %(line)d, %(field)s: %(message)s")
                % {"line": error.line, "field": error.field, "message": error.message}
                for error in dataset.invalid[:MAX_ERRORS_SHOWN]
            )
        if self.failure:
            lines.append(_("seeding failed: %(reason)s") % {"reason": self.failure})
        return lines


@dataclass(frozen=True)
class Dataset:
    """One file of the catalog and the function that loads it."""

    name: str
    filename: str
    load: Callable[[str], DatasetReport]


def _load_ingredients(text: str) -> DatasetReport:
    parsed = parse_ingredients(text)
    result = apply_ingredients(parsed.rows, update_existing=False, fill_blank_aisle=True)
    return DatasetReport("ingredients", result.created, result.skipped, parsed.errors)


def _load_tools(text: str) -> DatasetReport:
    parsed = parse_tools(text)
    result = apply_tools(parsed.rows, update_existing=False)
    return DatasetReport("tools", result.created, result.skipped, parsed.errors)


# Order matters: later datasets (recipes, added in a later phase) refer to earlier ones by key.
DATASETS: tuple[Dataset, ...] = (
    Dataset("ingredients", "ingredients.csv", _load_ingredients),
    Dataset("tools", "tools.csv", _load_tools),
)


def seed_catalog(source: CatalogSource) -> SeedReport:
    """Load every dataset from ``source``. Stops at the first file that cannot be used."""
    reports: list[DatasetReport] = []
    for dataset in DATASETS:
        try:
            report = dataset.load(source.fetch(dataset.filename))
        except (CatalogFetchError, CatalogFileError) as error:
            logger.warning("catalog seeding stopped at %s: %s", dataset.filename, error)
            return SeedReport(tuple(reports), f"{dataset.filename}: {error}")
        reports.append(report)
        logger.info(
            "catalog dataset seeded",
            extra={"dataset": dataset.name, "added": report.added, "invalid": len(report.invalid)},
        )
    # Recipes come last: they refer to ingredients and tools by key. Imported here because the
    # recipes app depends on this one, not the other way round.
    from recipes.seeding import seed_recipes

    try:
        reports.append(seed_recipes(source))
    except (CatalogFetchError, CatalogFileError) as error:
        logger.warning("catalog seeding stopped at recipes: %s", error)
        return SeedReport(tuple(reports), str(error))
    return SeedReport(tuple(reports), None)
