"""The plan: what a household intends to cook, eat from stock or buy, and for how many portions.

There are no dates, weeks or meal slots: the plan is one running list in the order items were
added. A planned item keeps a snapshot of its title, so deleting its recipe never loses it.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from catalog.models import Food
from households.models import Household
from inventory.models import StockItem
from recipes.models import Recipe

MAX_PORTIONS = 100
MAX_TITLE_LENGTH = 120
MAX_NOTE_LENGTH = 200


class Kind(models.TextChoices):
    COOK = "cook", _("Cook")
    PREP = "prep", _("Meal prep")
    STOCK = "stock", _("Eat from stock")
    BUY = "buy", _("Buy food")


class Status(models.TextChoices):
    PLANNED = "planned", _("Planned")
    DONE = "done", _("Done")


class PlanEntry(models.Model):
    """One planned item."""

    household = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="plan_entries")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    recipe = models.ForeignKey(
        Recipe, null=True, blank=True, on_delete=models.SET_NULL, related_name="plan_entries"
    )
    stock_item = models.ForeignKey(
        StockItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    food = models.ForeignKey(
        Food, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    quantity = models.DecimalField(
        _("amount"), max_digits=10, decimal_places=3, null=True, blank=True
    )
    title = models.CharField(_("name"), max_length=MAX_TITLE_LENGTH)
    servings = models.PositiveSmallIntegerField(_("portions"))
    note = models.CharField(_("note"), max_length=MAX_NOTE_LENGTH, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    done_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["household", "status", "id"], name="plan_household_idx")]
        constraints = [
            models.CheckConstraint(condition=~models.Q(title=""), name="plan_entry_has_title"),
            models.CheckConstraint(
                condition=models.Q(servings__gte=1, servings__lte=MAX_PORTIONS),
                name="plan_entry_portions_in_range",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=["cook", "prep"], stock_item__isnull=True, food__isnull=True
                )
                | models.Q(kind="stock", recipe__isnull=True, food__isnull=True)
                | models.Q(
                    kind="buy",
                    recipe__isnull=True,
                    stock_item__isnull=True,
                    food__isnull=False,
                    quantity__gt=0,
                ),
                name="plan_entry_kind_references",
            ),
            models.CheckConstraint(
                condition=models.Q(status="planned", done_at__isnull=True)
                | models.Q(status="done", done_at__isnull=False),
                name="plan_entry_done_time",
            ),
        ]

    def __str__(self) -> str:
        return self.title
