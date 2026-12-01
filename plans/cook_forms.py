"""Forms for cooking an item and for eating a prepared dish."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from inventory.defaults import format_quantity, plain_decimal
from inventory.forms import LOCATION_CHOICES
from plans.cooking import (
    DEFAULT_PLACE,
    MAX_STORED_ROWS,
    CookInput,
    ExtraLine,
    LineSuggestion,
    StoredPortions,
    Suggestion,
)
from plans.models import MAX_PORTIONS

AMOUNT_DIGITS = 10
AMOUNT_PLACES = 3
SHOWN_EXTRA_ROWS = 3
SHOWN_STORED_ROWS = MAX_STORED_ROWS


def _amount(label: Any, initial: Decimal | None = None) -> forms.DecimalField:
    return forms.DecimalField(
        label=label,
        required=False,
        localize=True,
        min_value=Decimal(0),
        max_digits=AMOUNT_DIGITS,
        decimal_places=AMOUNT_PLACES,
        initial=initial,
        widget=forms.TextInput(
            attrs={"inputmode": "decimal", "autocomplete": "off", "enterkeyhint": "done"}
        ),
    )


@dataclass(frozen=True)
class LineRow:
    """One ingredient line of the cook form, with its bound fields."""

    line: LineSuggestion
    amount: Any
    level: Any
    in_stock_text: str


class CookForm(forms.Form):
    """What the cook agrees to: ingredient amounts, other stock used, portions to store."""

    servings_cooked = forms.IntegerField(
        min_value=1, max_value=MAX_PORTIONS, widget=forms.HiddenInput()
    )

    def __init__(
        self,
        *args: Any,
        suggestion: Suggestion,
        stock_choices: list[tuple[str, str]],
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.suggestion = suggestion
        self.initial.setdefault("servings_cooked", suggestion.servings)
        for line in suggestion.lines:
            if line.is_level:
                self.fields[f"level_{line.line_id}"] = forms.BooleanField(
                    label=_("One level lower"), required=False
                )
            else:
                amount = plain_decimal(line.amount) if line.amount is not None else None
                self.fields[f"amount_{line.line_id}"] = _amount(line.label, amount)
        choices = [("", "—"), *stock_choices]
        for index in range(SHOWN_EXTRA_ROWS):
            self.fields[f"extra_item_{index}"] = forms.ChoiceField(
                label=_("Stock line"), required=False, choices=choices
            )
            self.fields[f"extra_amount_{index}"] = _amount(_("Amount used"))
        stored = suggestion.stored
        for index in range(SHOWN_STORED_ROWS):
            first = index == 0
            self.fields[f"stored_portions_{index}"] = forms.IntegerField(
                label=_("Portions"),
                required=False,
                min_value=0,
                max_value=MAX_PORTIONS,
                initial=stored.portions if first else None,
                widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
            )
            self.fields[f"stored_location_{index}"] = forms.ChoiceField(
                label=_("Where"), choices=LOCATION_CHOICES, initial=stored.location, required=False
            )
            self.fields[f"stored_expiry_{index}"] = forms.DateField(
                label=_("Expires"),
                required=False,
                initial=stored.expiry_date if first else None,
                widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            )

    @property
    def line_rows(self) -> list[LineRow]:
        rows = []
        for line in self.suggestion.lines:
            amount = None if line.is_level else self[f"amount_{line.line_id}"]
            level = self[f"level_{line.line_id}"] if line.is_level else None
            text = (
                "" if line.in_stock is None else format_quantity(line.measure, line.in_stock, None)
            )
            rows.append(LineRow(line, amount, level, text))
        return rows

    @property
    def extra_rows(self) -> list[tuple[Any, Any]]:
        return [
            (self[f"extra_item_{i}"], self[f"extra_amount_{i}"]) for i in range(SHOWN_EXTRA_ROWS)
        ]

    @property
    def stored_rows(self) -> list[tuple[Any, Any, Any]]:
        return [
            (self[f"stored_portions_{i}"], self[f"stored_location_{i}"], self[f"stored_expiry_{i}"])
            for i in range(SHOWN_STORED_ROWS)
        ]

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        for index in range(SHOWN_EXTRA_ROWS):
            name = f"extra_amount_{index}"
            if (
                cleaned.get(f"extra_item_{index}")
                and not cleaned.get(name)
                and name not in self.errors
            ):
                self.add_error(name, _("Give an amount."))
        return cleaned

    def to_input(self) -> CookInput:
        data = self.cleaned_data
        amounts: dict[int, Decimal | None] = {}
        levels: set[int] = set()
        for line in self.suggestion.lines:
            if line.is_level:
                if data.get(f"level_{line.line_id}"):
                    levels.add(line.line_id)
            else:
                amounts[line.line_id] = data.get(f"amount_{line.line_id}")
        extras = tuple(
            ExtraLine(int(data[f"extra_item_{i}"]), data[f"extra_amount_{i}"])
            for i in range(SHOWN_EXTRA_ROWS)
            if data.get(f"extra_item_{i}") and data.get(f"extra_amount_{i}")
        )
        stored = tuple(
            StoredPortions(
                data[f"stored_portions_{i}"],
                data.get(f"stored_location_{i}") or DEFAULT_PLACE,
                data.get(f"stored_expiry_{i}"),
            )
            for i in range(SHOWN_STORED_ROWS)
            if data.get(f"stored_portions_{i}")
        )
        return CookInput(data["servings_cooked"], amounts, frozenset(levels), extras, stored)


class EatForm(forms.Form):
    """How many portions of a prepared dish were eaten."""

    portions = forms.DecimalField(
        label=_("Portions eaten"),
        localize=True,
        min_value=Decimal("0.001"),
        max_digits=AMOUNT_DIGITS,
        decimal_places=AMOUNT_PLACES,
        widget=forms.TextInput(
            attrs={"inputmode": "decimal", "autocomplete": "off", "enterkeyhint": "done"}
        ),
    )
