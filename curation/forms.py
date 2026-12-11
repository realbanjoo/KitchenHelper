"""Forms of the curation pages."""

from decimal import Decimal
from typing import Any, cast

from django import forms
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _

from catalog.models import MEASURE_TYPE_CHOICES, Aisle, Food, Tool


class _CatalogEntryForm(forms.Form):
    key = forms.CharField(
        label=_("Key"), max_length=64, help_text=_("Lowercase letters, digits, _")
    )
    name_en = forms.CharField(label=_("English name"), max_length=120)
    name_fr = forms.CharField(label=_("French name"), max_length=120)


class PromoteFoodForm(_CatalogEntryForm):
    """Promote a household food: names, key, and a new measure with its conversion if needed."""

    measure_type = forms.ChoiceField(label=_("Measured by"), choices=MEASURE_TYPE_CHOICES)
    factor = forms.DecimalField(
        label=_("Conversion"),
        required=False,
        min_value=Decimal("0.000001"),
        decimal_places=6,
        help_text=_("Only when the measure changes: one old unit equals this many new units."),
    )
    aisle = forms.ChoiceField(label=_("Aisle"), choices=Aisle.choices)


class MergeFoodForm(forms.Form):
    """Merge a household food (and chosen same-name foods) into one catalog food."""

    target = forms.ModelChoiceField(
        label=_("Catalog food"), queryset=Food.objects.filter(household__isnull=True)
    )
    factor = forms.DecimalField(
        label=_("Conversion"),
        required=False,
        min_value=Decimal("0.000001"),
        decimal_places=6,
        help_text=_("Only when the unit differs: one old unit equals this many new units."),
    )
    also = forms.ModelMultipleChoiceField(
        label=_("Also merge foods with the same name"),
        queryset=Food.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def limit_also_to(self, foods: QuerySet[Food]) -> None:
        """Offer only these foods as the extra ones to merge."""
        field = cast("forms.ModelMultipleChoiceField[Food]", self.fields["also"])
        field.queryset = foods


class PromoteRecipeForm(_CatalogEntryForm):
    """Promote a household recipe."""


class PromoteToolForm(_CatalogEntryForm):
    """Link a custom tool name to a catalog tool: pick one, or fill in a new one."""

    existing = forms.ModelChoiceField(
        label=_("Existing catalog tool"),
        queryset=Tool.objects.all(),
        required=False,
        help_text=_("Leave empty to create a new catalog tool from the fields below."),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for name in ("key", "name_en", "name_fr"):
            self.fields[name].required = False
