"""What the plan page reads: planned items with what each lacks, and the recently done ones."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from catalog.measures import MeasureType
from households.models import Household
from inventory.defaults import format_portions, format_quantity
from plans import coverage as plan_coverage
from plans.coverage import FromPlan, Shortage
from plans.models import Kind, PlanEntry, Status


@dataclass(frozen=True)
class ItemView:
    """One planned item, ready to show."""

    entry: PlanEntry
    kind_label: str
    portions_text: str
    short: tuple[Shortage, ...]
    missing_tools: tuple[str, ...]
    done: bool
    from_plan: tuple[FromPlan, ...] = ()

    @property
    def can_cook(self) -> bool:
        return not self.done and self.entry.kind in (Kind.COOK, Kind.PREP)

    @property
    def has_recipe(self) -> bool:
        return self.entry.recipe_id is not None

    @property
    def can_eat(self) -> bool:
        return (
            not self.done and self.entry.kind == Kind.STOCK and self.entry.stock_item_id is not None
        )

    @property
    def can_finish(self) -> bool:
        return not self.done and self.entry.kind == Kind.BUY

    @property
    def covered(self) -> bool:
        """Cook and prep items only: nothing short (tools are shown apart)."""
        return self.entry.kind in (Kind.COOK, Kind.PREP) and not self.short


@dataclass(frozen=True)
class PlanView:
    planned: tuple[ItemView, ...]
    recently_done: tuple[ItemView, ...]


def _amount_text(entry: PlanEntry) -> str:
    """The portions of a cook, prep or stock item; the amount, with its unit, of an item to buy."""
    if entry.kind == Kind.BUY and entry.food is not None and entry.quantity is not None:
        return format_quantity(MeasureType(entry.food.measure_type), entry.quantity, None)
    return format_portions(Decimal(entry.servings))


def plan_view(household: Household) -> PlanView:
    """The household's plan: a fixed number of queries, however many items."""
    entries = list(
        PlanEntry.objects.filter(household=household).select_related(
            "recipe__output_food", "stock_item", "food"
        )
    )
    covered = plan_coverage.coverage(household, entries)
    planned: list[ItemView] = []
    done: list[ItemView] = []
    for entry in entries:
        found = covered.get(entry.pk)
        view = ItemView(
            entry=entry,
            kind_label=str(Kind(entry.kind).label),
            portions_text=_amount_text(entry),
            short=found.short if found else (),
            missing_tools=found.missing_tools if found else (),
            done=entry.status == Status.DONE,
            from_plan=found.from_plan if found else (),
        )
        (done if view.done else planned).append(view)
    done.sort(key=lambda view: (view.entry.done_at, view.entry.pk), reverse=True)
    return PlanView(tuple(planned), tuple(done))
