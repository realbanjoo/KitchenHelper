"""The shared catalog: foods and tools, each with an English and a French name.

Households can also have foods of their own (a ``Food`` with a household and one name)."""

from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import translation
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from catalog.measures import LOCATION_CHOICES, UNIT_FOR, MeasureType
from core.i18n import normalize, pick_name

KEY_VALIDATOR = RegexValidator(
    r"^[a-z0-9][a-z0-9_]{0,63}$",
    message=_("Use lowercase letters, digits and underscores, starting with a letter or digit."),
)

MEASURE_TYPE_CHOICES = [(member.value, member.value.capitalize()) for member in MeasureType]


class Aisle(models.TextChoices):
    """Where to find a food in a shop. Declared in the order a shopper walks."""

    PRODUCE = "produce", _("Produce")
    BAKERY = "bakery", _("Bakery")
    MEAT_FISH = "meat_fish", _("Meat and fish")
    DAIRY_EGGS = "dairy_eggs", _("Dairy and eggs")
    PANTRY = "pantry", _("Dry goods")
    DRINKS = "drinks", _("Drinks")
    FROZEN = "frozen", _("Frozen")
    OTHER = "other", _("Other")


AISLE_ORDER = tuple(member.value for member in Aisle)


class Food(models.Model):
    """Anything that is eaten, bought, kept in stock or cooked: flour, cooked rice, a lasagne.

    A food is either part of the shared catalog (no household, a key and both names) or belongs to
    one household (no key, one name). Its unit is the same everywhere it is used.
    """

    household = models.ForeignKey(
        "households.Household",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="foods",
        help_text=_("Empty for a catalog food; set for a food only this household sees."),
    )
    key = models.CharField(
        _("key"),
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        validators=[KEY_VALIDATOR],
        help_text=_("Stable identifier used by recipes and catalog files. Never change it."),
    )
    # A household food has one name, kept in name_en (name_for falls back to it in any language).
    name_en = models.CharField(_("English name"), max_length=120, blank=True)
    name_fr = models.CharField(_("French name"), max_length=120, blank=True)
    # The names as they are compared (no case, no accents, one space), filled by refresh_name_keys.
    name_key = models.CharField(max_length=120, blank=True, editable=False, db_index=True)
    name_fr_key = models.CharField(max_length=120, blank=True, editable=False, db_index=True)
    measure_type = models.CharField(_("measured by"), max_length=10, choices=MEASURE_TYPE_CHOICES)
    unit = models.CharField(_("unit"), max_length=10)
    default_location = models.CharField(
        _("usual storage place"), max_length=10, choices=LOCATION_CHOICES
    )
    default_shelf_life_days = models.PositiveIntegerField(
        _("usual shelf life (days)"), null=True, blank=True
    )
    default_pack_size = models.DecimalField(
        _("usual pack size"), max_digits=10, decimal_places=3, null=True, blank=True
    )
    always_available = models.BooleanField(
        _("always available"),
        default=False,
        help_text=_("Always at hand (like water): never on a grocery list or in stock."),
    )
    aisle = models.CharField(_("aisle"), max_length=12, choices=Aisle.choices, default=Aisle.OTHER)
    icon = models.CharField(
        _("icon"),
        max_length=40,
        blank=True,
        default="",
        help_text=_("Name of a picture in core/static/core/foods; empty shows the aisle icon."),
    )
    essential = models.BooleanField(
        _("essential"),
        default=False,
        help_text=_("A common food every phone keeps in its saved list, so it works offline."),
    )
    match_dismissed = models.BooleanField(
        default=False,
        help_text=_("The household said this is not a catalog food: do not ask again."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key", "name_en"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(household__isnull=False) & ~models.Q(name_en=""))
                | (
                    models.Q(household__isnull=True)
                    & ~models.Q(name_en="")
                    & ~models.Q(name_fr="")
                    & models.Q(key__isnull=False)
                    & ~models.Q(key="")
                ),
                name="food_catalog_or_household_shape",
            ),
            models.CheckConstraint(
                condition=models.Q(household__isnull=True) | models.Q(key__isnull=True),
                name="household_food_has_no_key",
            ),
            models.CheckConstraint(
                condition=models.Q(household__isnull=True) | models.Q(essential=False),
                name="only_catalog_foods_are_essential",
            ),
            models.UniqueConstraint(
                "household",
                "name_key",
                condition=models.Q(household__isnull=False),
                name="unique_household_food_name",
            ),
        ]

    def __str__(self) -> str:
        return self.name_en or self.name_fr

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.refresh_name_keys()
        fields = kwargs.get("update_fields")
        if fields is not None:
            kwargs["update_fields"] = {*fields, "name_key", "name_fr_key"}
        super().save(*args, **kwargs)

    def refresh_name_keys(self) -> None:
        """Fill ``name_key`` and ``name_fr_key``: the one rule every name lookup uses."""
        self.name_key = normalize(self.name_en)
        self.name_fr_key = normalize(self.name_fr)

    @property
    def is_catalog(self) -> bool:
        return self.household_id is None

    @property
    def is_portions(self) -> bool:
        """A cooked dish, counted in portions."""
        return self.measure_type == MeasureType.PORTIONS

    def clean(self) -> None:
        errors: dict[str, str] = {}
        try:
            measure_type = MeasureType(self.measure_type)
        except ValueError:
            return  # the field check already reports an unknown measure type
        if self.unit != UNIT_FOR[measure_type]:
            errors["unit"] = gettext("The unit for this measure type is %(unit)s.") % {
                "unit": UNIT_FOR[measure_type]
            }
        if self.default_pack_size is not None and (
            measure_type is MeasureType.LEVEL or self.always_available
        ):
            errors["default_pack_size"] = gettext(
                "Level and always-available foods have no pack size."
            )
        if errors:
            raise ValidationError(errors)

    def name_for(self, language: str | None) -> str:
        """The name in the given language, falling back to the other one if it is blank."""
        return pick_name(self.name_en, self.name_fr, language)

    @property
    def display_name(self) -> str:
        return self.name_for(translation.get_language())


def visible_foods(household: Any) -> models.Q:
    """The foods a household can use: the catalog's and its own."""
    return models.Q(household__isnull=True) | models.Q(household=household)


def visible_tools(household: Any) -> models.Q:
    """The tools a household can use: the catalog's and its own."""
    return models.Q(household__isnull=True) | models.Q(household=household)


class Tool(models.Model):
    """A kitchen tool (a pan, a pot, a blender).

    Like a food, a tool is either part of the shared catalog (no household, a key and both names)
    or belongs to one household (no key, one name).
    """

    household = models.ForeignKey(
        "households.Household",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tools",
        help_text=_("Empty for a catalog tool; set for a tool only this household sees."),
    )
    key = models.CharField(
        _("key"),
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        validators=[KEY_VALIDATOR],
        help_text=_("Stable identifier used by recipes and catalog files. Never change it."),
    )
    name_en = models.CharField(_("English name"), max_length=120)
    name_fr = models.CharField(_("French name"), max_length=120, blank=True)
    # The names as they are compared (no case, no accents, one space), filled by save().
    name_key = models.CharField(max_length=120, blank=True, editable=False)
    name_fr_key = models.CharField(max_length=120, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key", "name_en"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(name_en=""), name="tool_name_en_not_blank"),
            models.CheckConstraint(
                condition=models.Q(household__isnull=False) | ~models.Q(name_fr=""),
                name="tool_catalog_name_fr_not_blank",
            ),
            models.CheckConstraint(
                condition=(models.Q(household__isnull=True) & models.Q(key__isnull=False))
                | (models.Q(household__isnull=False) & models.Q(key__isnull=True)),
                name="tool_catalog_has_key_household_has_none",
            ),
            models.UniqueConstraint(
                "household",
                "name_key",
                condition=models.Q(household__isnull=False),
                name="unique_household_tool_name",
            ),
        ]

    def __str__(self) -> str:
        return self.name_en

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.refresh_name_keys()
        fields = kwargs.get("update_fields")
        if fields is not None:
            kwargs["update_fields"] = {*fields, "name_key", "name_fr_key"}
        super().save(*args, **kwargs)

    def refresh_name_keys(self) -> None:
        """Fill ``name_key`` and ``name_fr_key``: the one rule every name lookup uses."""
        self.name_key = normalize(self.name_en)
        self.name_fr_key = normalize(self.name_fr)

    @property
    def is_catalog(self) -> bool:
        return self.household_id is None

    def name_for(self, language: str | None) -> str:
        """The name in the given language, falling back to the other one if it is blank."""
        return pick_name(self.name_en, self.name_fr, language)

    @property
    def display_name(self) -> str:
        return self.name_for(translation.get_language())


class CatalogChange(models.Model):
    """A record of one curation step (promote or merge). Conversions cannot be undone, so this
    says what was done, by whom, and how many rows moved."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    kind = models.CharField(max_length=30)
    source = models.CharField(max_length=255)
    target = models.CharField(max_length=255)
    factor = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    counts = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.kind}: {self.source} -> {self.target}"
