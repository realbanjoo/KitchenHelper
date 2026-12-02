"""Forms for planning an item. The fields depend on the kind of item."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from catalog.measures import MeasureType
from inventory.defaults import format_portions, plain_decimal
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
            self.fields.pop("servings")  # buying: an amount of a food, not portions
            self.fields = {
                "food_name": forms.CharField(
                    label=_("Food"),
                    max_length=MAX_TITLE_LENGTH,
                    widget=forms.TextInput(
                        attrs={"list": "food-names", "autocomplete": "off", "enterkeyhint": "next"}
                    ),
                ),
                "quantity": forms.DecimalField(
                    label=_("Amount (g, ml or pieces; portions for a dish)"),
                    localize=True,
                    min_value=Decimal("0.001"),
                    max_digits=10,
                    decimal_places=3,
                    widget=forms.TextInput(
                        attrs={
                            "inputmode": "decimal",
                            "autocomplete": "off",
                            "enterkeyhint": "done",
                        }
                    ),
                ),
                **self.fields,
            }

    def to_input(self) -> EntryInput:
        data = self.cleaned_data
        stock_id = data.get("stock_item")
        return EntryInput(
            kind=self.kind,
            servings=data.get("servings") or 1,
            recipe_name=data.get("recipe_name", ""),
            food_name=data.get("food_name", ""),
            quantity=data.get("quantity"),
            note=data.get("note", ""),
            stock_item_id=int(stock_id) if stock_id else None,
        )


def initial_for(entry: PlanEntry) -> dict[str, Any]:
    """The values to show when changing a saved item."""
    return {
        "recipe_name": entry.title,
        "food_name": entry.title,
        "quantity": plain_decimal(entry.quantity) if entry.quantity is not None else None,
        "stock_item": str(entry.stock_item_id) if entry.stock_item_id else "",
        "servings": entry.servings,
        "note": entry.note,
    }
