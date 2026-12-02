"""Forms for cooking an item and for eating a prepared dish."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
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
    StoredOutput,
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


def format_unit(food: Any) -> str:
    """The unit a food's amounts are in, in words people read (portions, g, ml, pieces)."""
    return str({"portion": _("portions"), "item": _("pieces")}.get(food.unit, food.unit))


def signature_of(suggestion: Suggestion) -> str:
    """The recipe line ids the form was built from (they change whenever the recipe is edited)."""
    return ",".join(str(line.line_id) for line in suggestion.lines)


@dataclass(frozen=True)
class LineRow:
    """One food line of the cook form, with its bound fields."""

    line: LineSuggestion
    amount: Any
    level: Any
    in_stock_text: str


class CookForm(forms.Form):
    """What the cook agrees to: food amounts, other stock used, portions to store."""

    servings_cooked = forms.IntegerField(
        label=_("Portions cooked"),
        min_value=1,
        max_value=MAX_PORTIONS,
        widget=forms.TextInput(
            attrs={"inputmode": "numeric", "autocomplete": "off", "enterkeyhint": "done"}
        ),
    )
    # The portions the amounts were calculated for, and the recipe lines they belong to. They let
    # the server tell that the portions were changed (recalculate, do not cook) or that the recipe
    # was edited meanwhile (the field names are no longer valid).
    suggested_for = forms.IntegerField(required=False, widget=forms.HiddenInput())
    lines = forms.CharField(required=False, widget=forms.HiddenInput())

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
        self.initial.setdefault("suggested_for", suggestion.servings)
        self.initial.setdefault("lines", signature_of(suggestion))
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
        output = suggestion.output
        unit_label = format_unit(output.food)
        for index in range(SHOWN_STORED_ROWS):
            first = index == 0
            self.fields[f"stored_amount_{index}"] = _amount(
                _("Amount (%(unit)s)") % {"unit": unit_label},
                plain_decimal(output.keep) if first else None,
            )
            self.fields[f"stored_location_{index}"] = forms.ChoiceField(
                label=_("Where"), choices=LOCATION_CHOICES, initial=output.location, required=False
            )
            self.fields[f"stored_expiry_{index}"] = forms.DateField(
                label=_("Expires"),
                required=False,
                initial=output.expiry_date if first else None,
                widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            )

    def _has_input_or_errors(self, names: list[str]) -> bool:
        return any(self[name].errors or self[name].value() for name in names)

    @property
    def extras_open(self) -> bool:
        """Open the "other stock" section when a row holds a value or an error."""
        names = [f"extra_item_{i}" for i in range(SHOWN_EXTRA_ROWS)]
        names += [f"extra_amount_{i}" for i in range(SHOWN_EXTRA_ROWS)]
        return self._has_input_or_errors(names)

    @property
    def split_open(self) -> bool:
        """Open the "split between places" rows when one holds portions, a date or an error.

        The place always has a default, so it only counts when it has an error.
        """
        names = []
        for i in range(1, SHOWN_STORED_ROWS):
            names += [f"stored_amount_{i}", f"stored_expiry_{i}"]
        places_wrong = any(self[f"stored_location_{i}"].errors for i in range(1, SHOWN_STORED_ROWS))
        return places_wrong or self._has_input_or_errors(names)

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
            (self[f"stored_amount_{i}"], self[f"stored_location_{i}"], self[f"stored_expiry_{i}"])
            for i in range(SHOWN_STORED_ROWS)
        ]

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        for index in range(SHOWN_EXTRA_ROWS):
            item, amount = f"extra_item_{index}", f"extra_amount_{index}"
            if cleaned.get(item) and not cleaned.get(amount) and amount not in self.errors:
                self.add_error(amount, _("Give an amount."))
            elif cleaned.get(amount) and not cleaned.get(item) and item not in self.errors:
                self.add_error(item, _("Pick a stock line."))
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
            StoredOutput(
                data[f"stored_amount_{i}"],
                data.get(f"stored_location_{i}") or DEFAULT_PLACE,
                data.get(f"stored_expiry_{i}"),
            )
            for i in range(SHOWN_STORED_ROWS)
            if data.get(f"stored_amount_{i}")
        )
        return CookInput(
            data["servings_cooked"], MappingProxyType(amounts), frozenset(levels), extras, stored
        )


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
