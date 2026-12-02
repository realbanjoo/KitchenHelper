"""Forms for planning an item. The fields depend on the kind of item."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from catalog.measures import MeasureType
from inventory.defaults import format_portions
from inventory.models import StockItem
from plans.models import MAX_NOTE_LENGTH, MAX_PORTIONS, MAX_TITLE_LENGTH, Kind, PlanEntry
from plans.services import EntryInput

RECIPE_KINDS = (Kind.COOK, Kind.PREP)


class EntryForm(forms.Form):
    """One planned item: a recipe (or free text, or a dish from stock), portions and a note."""

    servings = forms.IntegerField(
        label=_("Portions"),
        min_value=1,
        max_value=MAX_PORTIONS,
        initial=4,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
    )
    note = forms.CharField(label=_("Note"), required=False, max_length=MAX_NOTE_LENGTH)

    def __init__(self, *args: Any, kind: str, household: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.kind = kind
        if kind in RECIPE_KINDS:
            self.fields = {
                "recipe_name": forms.CharField(
                    label=_("Recipe"),
                    max_length=MAX_TITLE_LENGTH,
                    widget=forms.TextInput(
                        attrs={
                            "list": "recipe-names",
                            "autocomplete": "off",
                            "enterkeyhint": "next",
                        }
                    ),
                ),
                **self.fields,
            }
        elif kind == Kind.STOCK:
            dishes = StockItem.objects.filter(
                household=household, food__measure_type=MeasureType.PORTIONS
            ).select_related("food")
            choices = [
                (
                    str(line.pk),
                    f"{line.display_name} ({format_portions(line.amount or Decimal(0))})",
                )
                for line in dishes.order_by("expiry_date", "food__name_en")
            ]
            self.fields = {
                "stock_item": forms.ChoiceField(label=_("Dish"), choices=[("", "—"), *choices]),
                **self.fields,
            }
        else:
            self.fields = {
                "free_text": forms.CharField(
                    label=_("Name"), max_length=MAX_TITLE_LENGTH, widget=forms.TextInput()
                ),
                **self.fields,
            }

    def to_input(self) -> EntryInput:
        data = self.cleaned_data
        stock_id = data.get("stock_item")
        return EntryInput(
            kind=self.kind,
            servings=data["servings"],
            recipe_name=data.get("recipe_name", ""),
            free_text=data.get("free_text", ""),
            note=data.get("note", ""),
            stock_item_id=int(stock_id) if stock_id else None,
        )


def initial_for(entry: PlanEntry) -> dict[str, Any]:
    """The values to show when changing a saved item."""
    return {
        "recipe_name": entry.title,
        "free_text": entry.title,
        "stock_item": str(entry.stock_item_id) if entry.stock_item_id else "",
        "servings": entry.servings,
        "note": entry.note,
    }
