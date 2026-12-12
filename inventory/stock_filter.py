"""Filter, count, group and sort the stock table. Pure functions over rows already loaded."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from django.http import QueryDict

from catalog.measures import LOCATION_LABELS, StorageLocation
from catalog.models import AISLE_ORDER, Aisle
from core.i18n import normalize
from inventory.defaults import ExpiryStatus
from inventory.queries import StockRow

PLACES = tuple(place.value for place in StorageLocation)
EXPIRY_BUCKETS = ("expired", "soon", "fortnight", "later", "none")
GROUPS = ("aisle", "place", "none")
SORTS = ("expiry", "name", "place")
FORTNIGHT_DAYS = 14


def expiry_bucket(status: ExpiryStatus) -> str:
    """Expired, soon (the existing rule), next two weeks, later, or no date."""
    if status.state in ("expired", "soon", "none"):
        return status.state
    return "fortnight" if (status.days or 0) <= FORTNIGHT_DAYS else "later"


def _known(values: Iterable[str], allowed: tuple[str, ...]) -> frozenset[str]:
    return frozenset(value for value in values if value in allowed)


@dataclass(frozen=True)
class StockFilter:
    """What the panel asks for. Unknown values are dropped when parsing."""

    places: frozenset[str] = frozenset()
    expiry: frozenset[str] = frozenset()
    aisles: frozenset[str] = frozenset()
    text: str = ""
    group: str = "aisle"
    sort: str = "expiry"
    density: str = "comfortable"

    @classmethod
    def from_params(cls, params: QueryDict) -> "StockFilter":
        places = _known([*params.getlist("place"), *params.getlist("where")], PLACES)
        group, sort = params.get("group", ""), params.get("sort", "")
        return cls(
            places=places,
            expiry=_known(params.getlist("expiry"), EXPIRY_BUCKETS),
            aisles=_known(params.getlist("aisle"), AISLE_ORDER),
            text=params.get("q", "").strip(),
            group=group if group in GROUPS else "aisle",
            sort=sort if sort in SORTS else "expiry",
            density="compact" if params.get("density", "") == "compact" else "comfortable",
        )

    @property
    def is_active(self) -> bool:
        return bool(self.places or self.expiry or self.aisles or self.text)


def _matches(row: StockRow, f: StockFilter, *, skip: str = "") -> bool:
    if skip != "place" and f.places and row.item.location not in f.places:
        return False
    if skip != "expiry" and f.expiry and expiry_bucket(row.expiry) not in f.expiry:
        return False
    if skip != "aisle" and f.aisles and row.aisle not in f.aisles:
        return False
    if f.text:
        food = row.item.food
        wanted = normalize(f.text)
        names = (row.label, food.name_en, food.name_fr)
        if not any(wanted in normalize(name) for name in names):
            return False
    return True


def filter_stock(rows: Iterable[StockRow], f: StockFilter) -> list[StockRow]:
    return [row for row in rows if _matches(row, f)]


@dataclass(frozen=True)
class FacetCounts:
    """The numbers beside each checkbox, plus "N of M items"."""

    place: Mapping[str, int]
    expiry: Mapping[str, int]
    aisle: Mapping[str, int]
    shown: int
    total: int


def facet_counts(rows: list[StockRow], f: StockFilter) -> FacetCounts:
    """Each facet is counted with every other filter applied, but not its own."""
    place = dict.fromkeys(PLACES, 0)
    expiry = dict.fromkeys(EXPIRY_BUCKETS, 0)
    aisle = dict.fromkeys(AISLE_ORDER, 0)
    for row in rows:
        if _matches(row, f, skip="place") and row.item.location in place:
            place[row.item.location] += 1
        if _matches(row, f, skip="expiry"):
            expiry[expiry_bucket(row.expiry)] += 1
        if _matches(row, f, skip="aisle") and row.aisle in aisle:
            aisle[row.aisle] += 1
    return FacetCounts(place, expiry, aisle, sum(_matches(r, f) for r in rows), len(rows))


@dataclass(frozen=True)
class StockGroup:
    key: str
    label: str
    rows: list[StockRow]


@dataclass(frozen=True)
class GroupedStock:
    """Lines to use first, then the rest in groups."""

    pinned: list[StockRow]
    groups: list[StockGroup]


def _by_expiry(row: StockRow) -> tuple[bool, date, str]:
    return (row.item.expiry_date is None, row.item.expiry_date or date.max, row.label.casefold())


def _by_name(row: StockRow) -> tuple[str, bool, date]:
    return (row.label.casefold(), *_by_expiry(row)[:2])


def _by_place(row: StockRow) -> tuple[int, bool, date, str]:
    return (PLACES.index(row.item.location), *_by_expiry(row))


_SORT_KEYS: Mapping[str, Callable[[StockRow], tuple[object, ...]]] = {
    "expiry": _by_expiry,
    "name": _by_name,
    "place": _by_place,
}


def _group_of(row: StockRow, by: str) -> str:
    if by == "place":
        return str(row.item.location)
    if by == "aisle":
        return row.aisle if row.aisle in AISLE_ORDER else Aisle.OTHER.value
    return ""


def _group_label(key: str, by: str) -> str:
    if by == "place":
        return str(LOCATION_LABELS[StorageLocation(key)])
    return str(Aisle(key).label) if by == "aisle" else ""


def group_rows(rows: list[StockRow], f: StockFilter) -> GroupedStock:
    """Expired and soon lines pinned on top (soonest first); the rest grouped and sorted."""
    pinned = sorted(
        (row for row in rows if row.expiry.state in ("expired", "soon")), key=_by_expiry
    )
    pinned_ids = {row.item.pk for row in pinned}
    rest = sorted((row for row in rows if row.item.pk not in pinned_ids), key=_SORT_KEYS[f.sort])
    if f.group == "none":
        return GroupedStock(pinned, [StockGroup("", "", rest)] if rest else [])
    order = AISLE_ORDER if f.group == "aisle" else PLACES
    buckets: dict[str, list[StockRow]] = {key: [] for key in order}
    for row in rest:
        buckets[_group_of(row, f.group)].append(row)
    groups = [StockGroup(key, _group_label(key, f.group), r) for key, r in buckets.items() if r]
    return GroupedStock(pinned, groups)
