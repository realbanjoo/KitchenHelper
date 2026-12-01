"""The review form shown after shopping: every line pre-filled, ticked, and editable."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from catalog.measures import MeasureType
from groceries.queries import GroceryLine, GroceryList, MealLine, ToolLine
from groceries.services import BoughtIngredient, BoughtMeal, ShoppingInput
from inventory.defaults import Suggestion, plain_decimal
from inventory.forms import LOCATION_CHOICES, amount_field


@dataclass(frozen=True)
class IngredientRow:
    line: GroceryLine
    is_level: bool
    buy: Any
    amount: Any
    place: Any
    expiry: Any


@dataclass(frozen=True)
class MealRow:
    meal: MealLine
    buy: Any
    portions: Any
    place: Any
    expiry: Any


@dataclass(frozen=True)
class ToolRow:
    tool: ToolLine
    buy: Any


def field_key(token: str) -> str:
    """A form-safe name for a line, from its stable identity (never its position or language)."""
    return re.sub(r"[^a-z0-9]+", "_", token.lower()).strip("_")


def _place(suggestion: Suggestion) -> forms.ChoiceField:
    return forms.ChoiceField(
        label=_("Where"),
        choices=LOCATION_CHOICES,
        initial=suggestion.location.value,
        required=False,
    )


def _expiry(suggestion: Suggestion) -> forms.DateField:
    return forms.DateField(
        label=_("Expires"),
        required=False,
        initial=suggestion.expiry,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


def _ticked(label: Any) -> forms.BooleanField:
    return forms.BooleanField(label=label, required=False, initial=True)


class ShoppingForm(forms.Form):
    """What the user confirms after shopping. Field names follow the position on the list."""

    lines = forms.CharField(required=False, widget=forms.HiddenInput())

    def __init__(self, *args: Any, grocery: GroceryList, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.grocery = grocery
        self.initial.setdefault("lines", grocery.signature)
        for line in self.ingredient_lines:
            k = field_key(line.key)
            self.fields[f"buy_{k}"] = _ticked(_("Bought"))
            if MeasureType(line.item.measure_type) is not MeasureType.LEVEL:
                amount = amount_field(_("Amount"), required=False)
                suggested = line.suggestion.amount
                amount.initial = plain_decimal(suggested) if suggested else None
                self.fields[f"amount_{k}"] = amount
            self.fields[f"place_{k}"] = _place(line.suggestion)
            self.fields[f"expiry_{k}"] = _expiry(line.suggestion)
        for meal in grocery.meals:
            k = self.meal_key(meal)
            self.fields[f"buy_{k}"] = _ticked(_("Bought"))
            portions = amount_field(_("Portions"), required=False)
            portions.initial = Decimal(meal.portions)
            self.fields[f"portions_{k}"] = portions
            self.fields[f"place_{k}"] = _place(meal.suggestion)
            self.fields[f"expiry_{k}"] = _expiry(meal.suggestion)
        for tool in grocery.tools:
            self.fields[f"buy_{self.tool_key(tool)}"] = _ticked(_("I own it now"))

    @staticmethod
    def meal_key(meal: MealLine) -> str:
        return f"m_{meal.entry.pk}"

    @staticmethod
    def tool_key(tool: ToolLine) -> str:
        return f"t_{field_key(tool.token)}"

    @property
    def ingredient_lines(self) -> tuple[GroceryLine, ...]:
        return (*self.grocery.ingredients, *self.grocery.running_out)

    def _ingredient_row(self, line: GroceryLine) -> IngredientRow:
        k = field_key(line.key)
        is_level = MeasureType(line.item.measure_type) is MeasureType.LEVEL
        amount = None if is_level else self[f"amount_{k}"]
        return IngredientRow(
            line, is_level, self[f"buy_{k}"], amount, self[f"place_{k}"], self[f"expiry_{k}"]
        )

    @property
    def to_buy_rows(self) -> list[IngredientRow]:
        return [self._ingredient_row(line) for line in self.grocery.ingredients]

    @property
    def running_out_rows(self) -> list[IngredientRow]:
        return [self._ingredient_row(line) for line in self.grocery.running_out]

    @property
    def meal_rows(self) -> list[MealRow]:
        rows = []
        for meal in self.grocery.meals:
            k = self.meal_key(meal)
            rows.append(
                MealRow(
                    meal,
                    self[f"buy_{k}"],
                    self[f"portions_{k}"],
                    self[f"place_{k}"],
                    self[f"expiry_{k}"],
                )
            )
        return rows

    @property
    def tool_rows(self) -> list[ToolRow]:
        return [ToolRow(tool, self[f"buy_{self.tool_key(tool)}"]) for tool in self.grocery.tools]

    def full_clean(self) -> None:
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["aria-invalid"] = "true"

    @property
    def error_links(self) -> list[tuple[str, str, str]]:
        """One (field id, line label, message) per field error, for links in the summary."""
        labels = {field_key(line.key): line.label for line in self.ingredient_lines}
        labels |= {self.meal_key(meal): meal.title for meal in self.grocery.meals}
        links: list[tuple[str, str, str]] = []
        for name, errors in self.errors.items():
            if name not in self.fields:
                continue
            owner = labels.get(name.split("_", 1)[1], "")
            links.extend((self[name].auto_id, owner, str(message)) for message in errors)
        return links

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        ticked = False
        for line in self.ingredient_lines:
            k = field_key(line.key)
            if not cleaned.get(f"buy_{k}"):
                continue
            ticked = True
            name = f"amount_{k}"
            if name in self.fields and not cleaned.get(name) and name not in self.errors:
                self.add_error(name, _("Give an amount."))
        for meal in self.grocery.meals:
            k = self.meal_key(meal)
            if not cleaned.get(f"buy_{k}"):
                continue
            ticked = True
            name = f"portions_{k}"
            if not cleaned.get(name) and name not in self.errors:
                self.add_error(name, _("Give the portions."))
        ticked = ticked or any(cleaned.get(f"buy_{self.tool_key(t)}") for t in self.grocery.tools)
        if not ticked and not self.errors:
            self.add_error(None, _("Tick what you bought."))
        return cleaned

    def to_input(self) -> ShoppingInput:
        data = self.cleaned_data
        ingredients = []
        for line in self.ingredient_lines:
            k = field_key(line.key)
            if data.get(f"buy_{k}"):
                place = data.get(f"place_{k}") or line.suggestion.location.value
                ingredients.append(
                    BoughtIngredient(
                        line.key, data.get(f"amount_{k}"), place, data.get(f"expiry_{k}")
                    )
                )
        meals = []
        for meal in self.grocery.meals:
            k = self.meal_key(meal)
            if data.get(f"buy_{k}"):
                place = data.get(f"place_{k}") or meal.suggestion.location.value
                meals.append(
                    BoughtMeal(meal.entry.pk, data[f"portions_{k}"], place, data.get(f"expiry_{k}"))
                )
        tools = tuple(t.token for t in self.grocery.tools if data.get(f"buy_{self.tool_key(t)}"))
        return ShoppingInput(tuple(ingredients), tuple(meals), tools)
