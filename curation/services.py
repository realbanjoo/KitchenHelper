"""Catalog curation: turn what households created themselves into shared catalog entries.

Every operation has a ``preview_*`` that counts what would change without writing, and a
confirm step that runs in one transaction. Admins only. Conversions cannot be undone, so each
step leaves a ``CatalogChange`` record. The steps live in ``curation.foods`` and
``curation.catalog_entries``; this module is the one place callers import them from.
"""

from curation.catalog_entries import (
    preview_promote_tool,
    promote_recipe,
    promote_tool,
    recipe_blockers,
)
from curation.common import CurationError, CurationPreview
from curation.foods import (
    merge_foods,
    merge_own_food,
    preview_merge_foods,
    preview_promote_food,
    promote_food,
)

__all__ = [
    "CurationError",
    "CurationPreview",
    "merge_foods",
    "merge_own_food",
    "preview_merge_foods",
    "preview_promote_food",
    "preview_promote_tool",
    "promote_food",
    "promote_recipe",
    "promote_tool",
    "recipe_blockers",
]
