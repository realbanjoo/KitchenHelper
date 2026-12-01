"""Keeping the "recently done" list short, so the plan table stays small."""

from households.models import Household
from plans.models import PlanEntry, Status

KEEP_DONE = 10


def prune_done(household: Household, keep: int = KEEP_DONE) -> int:
    """Delete the household's done entries beyond the ``keep`` most recent. Returns how many."""
    recent = list(
        PlanEntry.objects.filter(household=household, status=Status.DONE)
        .order_by("-done_at", "-id")
        .values_list("pk", flat=True)[:keep]
    )
    removed, _ = (
        PlanEntry.objects.filter(household=household, status=Status.DONE)
        .exclude(pk__in=recent)
        .delete()
    )
    return removed
