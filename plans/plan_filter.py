"""Filter, count, group and sort the plan table. Pure functions over items already loaded."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from django.http import QueryDict
from django.utils.translation import gettext_lazy as _

from core.i18n import normalize
from inventory.stock_filter import Facet, FacetOption
from plans.models import Kind
from plans.queries import ItemView

if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise

KINDS = tuple(kind.value for kind in Kind)
STATUSES = ("short", "tool", "ready", "norecipe")
GROUPS = ("kind", "status", "none")
SORTS = ("added", "name")
STATUS_LABELS: "Mapping[str, StrOrPromise]" = {
    "short": _("Short of food"),
    "tool": _("Missing a tool"),
    "ready": _("Ready to cook"),
    "norecipe": _("Recipe removed"),
}


def status_bucket(item: ItemView) -> str:
    """The one state that matters most: no recipe, short of food, missing a tool, or ready."""
    if not item.has_recipe:
        return "norecipe"
    if item.short:
        return "short"
    return "tool" if item.missing_tools else "ready"


def _known(values: Iterable[str], allowed: tuple[str, ...]) -> frozenset[str]:
    return frozenset(value for value in values if value in allowed)


@dataclass(frozen=True)
class PlanFilter:
    """What the panel asks for. Unknown values are dropped when parsing."""

    kinds: frozenset[str] = frozenset()
    statuses: frozenset[str] = frozenset()
    text: str = ""
    group: str = "kind"
    sort: str = "added"
    density: str = "comfortable"

    @classmethod
    def from_params(cls, params: QueryDict) -> "PlanFilter":
        group, sort = params.get("group", ""), params.get("sort", "")
        return cls(
            kinds=_known(params.getlist("kind"), KINDS),
            statuses=_known(params.getlist("status"), STATUSES),
            text=params.get("q", "").strip(),
            group=group if group in GROUPS else "kind",
            sort=sort if sort in SORTS else "added",
            density="compact" if params.get("density", "") == "compact" else "comfortable",
        )

    @property
    def is_active(self) -> bool:
        return bool(self.kinds or self.statuses or self.text)


def _matches(item: ItemView, f: PlanFilter, *, skip: str = "") -> bool:
    if skip != "kind" and f.kinds and item.entry.kind not in f.kinds:
        return False
    if skip != "status" and f.statuses and status_bucket(item) not in f.statuses:
        return False
    return not f.text or normalize(f.text) in normalize(item.entry.title)


def filter_items(items: Iterable[ItemView], f: PlanFilter) -> list[ItemView]:
    return [item for item in items if _matches(item, f)]


@dataclass(frozen=True)
class FacetCounts:
    """The numbers beside each checkbox, plus "N of M items"."""

    kind: Mapping[str, int]
    status: Mapping[str, int]
    shown: int
    total: int


def facet_counts(items: list[ItemView], f: PlanFilter) -> FacetCounts:
    """Each facet is counted with every other filter applied, but not its own."""
    kind = dict.fromkeys(KINDS, 0)
    status = dict.fromkeys(STATUSES, 0)
    for item in items:
        if _matches(item, f, skip="kind") and item.entry.kind in kind:
            kind[item.entry.kind] += 1
        if _matches(item, f, skip="status"):
            status[status_bucket(item)] += 1
    return FacetCounts(kind, status, sum(_matches(i, f) for i in items), len(items))


@dataclass(frozen=True)
class PlanGroup:
    key: str
    label: str
    rows: list[ItemView]


@dataclass(frozen=True)
class GroupedPlan:
    groups: list[PlanGroup]


_SORT_KEYS: Mapping[str, Callable[[ItemView], tuple[Any, ...]]] = {
    "added": lambda item: (item.entry.pk,),
    "name": lambda item: (item.entry.title.casefold(), item.entry.pk),
}


def _group_of(item: ItemView, by: str) -> str:
    return str(item.entry.kind) if by == "kind" else status_bucket(item)


def group_items(items: list[ItemView], f: PlanFilter) -> GroupedPlan:
    """Group and sort the items. Plan order is the order added: it decides who takes the stock."""
    ordered = sorted(items, key=_SORT_KEYS[f.sort])
    if f.group == "none":
        return GroupedPlan([PlanGroup("", "", ordered)] if ordered else [])
    order = KINDS if f.group == "kind" else STATUSES
    labels = {k.value: str(k.label) for k in Kind} | {k: str(v) for k, v in STATUS_LABELS.items()}
    buckets: dict[str, list[ItemView]] = {key: [] for key in order}
    for item in ordered:
        buckets[_group_of(item, f.group)].append(item)
    return GroupedPlan([PlanGroup(key, labels[key], rows) for key, rows in buckets.items() if rows])


def panel_facets(f: PlanFilter, counts: FacetCounts) -> list[Facet]:
    """The two checkbox blocks of the panel (Kind, Status), ready to draw."""
    kind_labels = {kind.value: str(kind.label) for kind in Kind}
    status_labels = {key: str(label) for key, label in STATUS_LABELS.items()}
    blocks = [
        ("kind", _("Kind"), KINDS, kind_labels, counts.kind, f.kinds),
        ("status", _("Status"), STATUSES, status_labels, counts.status, f.statuses),
    ]
    return [
        Facet(
            name,
            str(title),
            [FacetOption(v, labels[v], numbers[v], v in chosen) for v in order],
        )
        for name, title, order, labels, numbers, chosen in blocks
    ]
