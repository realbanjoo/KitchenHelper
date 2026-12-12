"""What the grocery panel shows: which parts of the list, a search, grouping and row density."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.http import QueryDict
from django.utils.translation import gettext_lazy as _

from core.i18n import normalize
from inventory.stock_filter import Facet, FacetOption

if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise

PARTS = ("buy", "running", "tools")
PART_LABELS: "Mapping[str, StrOrPromise]" = {
    "buy": _("To buy"),
    "running": _("Running out"),
    "tools": _("Tools"),
}


@dataclass(frozen=True)
class GroceryFilter:
    """What the panel asks for. Unknown values are dropped when parsing."""

    parts: frozenset[str] = frozenset()
    text: str = ""
    group: str = "aisle"
    density: str = "comfortable"
    sort: str = ""  # the grocery list has no sort menu

    @classmethod
    def from_params(cls, params: QueryDict, *, group: str) -> "GroceryFilter":
        return cls(
            parts=frozenset(p for p in params.getlist("part") if p in PARTS),
            text=params.get("q", "").strip(),
            group=group,
            density="compact" if params.get("density", "") == "compact" else "comfortable",
        )

    @property
    def is_active(self) -> bool:
        return bool(self.parts or self.text)

    def shows(self, part: str) -> bool:
        return not self.parts or part in self.parts

    def matches(self, label: str) -> bool:
        return not self.text or normalize(self.text) in normalize(label)


@dataclass(frozen=True)
class GroceryCounts:
    """The numbers beside each checkbox, plus "N of M items"."""

    parts: Mapping[str, int]
    shown: int
    total: int


def panel_facets(f: GroceryFilter, counts: GroceryCounts) -> list[Facet]:
    """The one checkbox block of the panel (Show), ready to draw."""
    options = [FacetOption(p, str(PART_LABELS[p]), counts.parts[p], p in f.parts) for p in PARTS]
    return [Facet("part", str(_("Show")), options)]
