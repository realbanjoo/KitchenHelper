"""Household stock: lines of food, a change log and owned tools."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from catalog.measures import Level, MeasureType
from catalog.models import LOCATION_CHOICES, Food, Tool
from households.models import Household

LEVEL_CHOICES = [(member.value, member.value.replace("_", " ").capitalize()) for member in Level]
ZERO = Decimal(0)


class EventKind(models.TextChoices):
    SHOPPED = "shopped", _("Added")
    USED = "used", _("Used")
    MOVED = "moved", _("Moved")
    EDITED = "edited", _("Edited")
    DISCARDED = "discarded", _("Discarded")
    PREPARED = "prepared", _("Prepared")


class DiscardReason(models.TextChoices):
    EXPIRED = "expired", _("Expired")
    SPOILED = "spoiled", _("Spoiled")
    NOT_WANTED = "not_wanted", _("Not wanted")
    OTHER = "other", _("Other")


class StockItem(models.Model):
    """One line of stock: some food, with its own place and expiry date."""

    household = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="stock")
    # RESTRICT: a food in use cannot be deleted on its own, but a household food goes together with
    # its household (PROTECT would also block deleting the whole household).
    food = models.ForeignKey(Food, on_delete=models.RESTRICT, related_name="stock_lines")
    # The recipe a dish was cooked from. A string reference: recipes already depends on
    # inventory, so inventory must not import recipes.
    source_recipe = models.ForeignKey(
        "recipes.Recipe",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="prepared_stock",
    )
    amount = models.DecimalField(
        _("amount"), max_digits=10, decimal_places=3, null=True, blank=True
    )
    level = models.CharField(_("level"), max_length=15, blank=True, choices=LEVEL_CHOICES)
    location = models.CharField(_("where"), max_length=10, choices=LOCATION_CHOICES)
    expiry_date = models.DateField(_("expires"), null=True, blank=True)
    note = models.CharField(_("note"), max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["household", "expiry_date"], name="stock_expiry_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__isnull=False, level="")
                | models.Q(amount__isnull=True, level__gt=""),
                name="stock_amount_xor_level",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__isnull=True) | models.Q(amount__gte=0),
                name="stock_amount_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def display_name(self) -> str:
        return self.food.display_name

    @property
    def measure_type(self) -> MeasureType:
        return MeasureType(self.food.measure_type)


class StockEvent(models.Model):
    """What happened to stock: added, used, moved, edited or discarded. Never edited."""

    household = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="stock_events")
    item = models.ForeignKey(
        StockItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="events"
    )
    kind = models.CharField(max_length=10, choices=EventKind.choices)
    # The food, so its name can follow the reader's language; ``item_name`` is the name as saved,
    # kept for household foods and for foods removed since.
    food = models.ForeignKey(
        Food, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    item_name = models.CharField(max_length=160)
    unit = models.CharField(max_length=10, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    level = models.CharField(max_length=15, blank=True)
    reason = models.CharField(max_length=12, blank=True, choices=DiscardReason.choices)
    accepted_default = models.BooleanField(null=True, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        # The history page reads one household's events newest first.
        indexes = [
            models.Index(fields=["household", "-created_at", "-id"], name="stockevent_history_idx")
        ]

    def __str__(self) -> str:
        return f"{self.kind}: {self.item_name}"

    @property
    def display_name(self) -> str:
        """The food's name in the current language, else the name as it was saved."""
        return self.food.display_name if self.food is not None else self.item_name


class OwnedTool(models.Model):
    """A tool the household owns: a catalog tool, or a custom one with its own name."""

    household = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="owned_tools")
    tool = models.ForeignKey(
        Tool, null=True, blank=True, on_delete=models.PROTECT, related_name="owners"
    )
    custom_name = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tool__isnull=False, custom_name="")
                | models.Q(tool__isnull=True, custom_name__gt=""),
                name="owned_tool_catalog_or_custom",
            ),
            models.UniqueConstraint(fields=["household", "tool"], name="unique_owned_catalog_tool"),
            models.UniqueConstraint(
                Lower("custom_name"),
                "household",
                condition=~models.Q(custom_name=""),
                name="unique_owned_custom_tool",
            ),
        ]

    def __str__(self) -> str:
        return self.custom_name or (self.tool.display_name if self.tool is not None else "")
