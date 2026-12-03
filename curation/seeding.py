"""Seed the whole catalog: foods and tools first, then the recipes that refer to them by key."""

import logging

from catalog.csv_io import CatalogFileError
from catalog.github_source import CatalogFetchError, CatalogSource
from catalog.seeding import SeedReport, seed_foods_and_tools
from recipes.seeding import seed_recipes

logger = logging.getLogger(__name__)


def seed_catalog(source: CatalogSource) -> SeedReport:
    """Load every dataset from ``source``. Stops at the first file that cannot be used."""
    first = seed_foods_and_tools(source)
    if first.failure:
        return first
    try:
        recipes = seed_recipes(source)
    except (CatalogFetchError, CatalogFileError) as error:
        logger.warning("catalog seeding stopped at recipes: %s", error)
        return SeedReport(first.datasets, str(error))
    return SeedReport((*first.datasets, recipes), None)
