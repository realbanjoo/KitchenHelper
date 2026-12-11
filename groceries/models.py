"""Grocery items a household types in by hand, next to the ones worked out from the plan."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from households.models import Household

MAX_NAME_LENGTH = 120
MAX_QUANTITY_LENGTH = 20
MAX_UNIT_LENGTH = 20
MAX_MANUAL_ITEMS = 100


class ManualGroceryItem(models.Model):
    """Something to buy that is not tied to a recipe: free text, an optional quantity and unit.

    These items never reach stock (they have no food), so ticking one only means "got it" and the
    household removes it when it is done with it.
    """

    household = models.ForeignKey(
        Household, on_delete=models.CASCADE, related_name="manual_grocery_items"
    )
    name = models.CharField(_("name"), max_length=MAX_NAME_LENGTH)
    quantity = models.CharField(_("quantity"), max_length=MAX_QUANTITY_LENGTH, blank=True)
    unit = models.CharField(_("unit"), max_length=MAX_UNIT_LENGTH, blank=True)
    done = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["household", "id"], name="manual_grocery_household_idx")]
        constraints = [
            models.CheckConstraint(condition=~models.Q(name=""), name="manual_grocery_has_name"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def amount_text(self) -> str:
        """The quantity and unit as typed, for example "2 packs"; empty when neither was given."""
        return " ".join(part for part in (self.quantity, self.unit) if part)
