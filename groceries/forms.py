"""The review form shown after shopping: every line pre-filled, ticked, and editable."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from django import forms
from django.utils.formats import date_format
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from catalog.icons import icon_for_food
from catalog.measures import LOCATION_CHOICES, MeasureType
from groceries.grocery_filter import GroceryCounts, GroceryFilter
from groceries.models import MAX_NAME_LENGTH, MAX_QUANTITY_LENGTH, MAX_UNIT_LENGTH
from groceries.queries import GroceryLine, GroceryList, ToolLine, by_aisle, by_recipe
from groceries.services import BoughtIngredient, ShoppingInput
from inventory.defaults import Suggestion, plain_decimal
from inventory.forms import amount_field

GROUPS = ("aisle", "recipe")
DEFAULT_GROUP = "aisle"


_UNIT_NAMES = {"item": _("pieces"), "portion": _("portions")}


@dataclass(frozen=True)
class Row:
    """One line of the checklist: what it is, its bound fields, and the defaults shown in words."""

    label: str
    hint: str
    buy: Any
    amount: Any  # the amount or portions field; None for a level item
    unit: str
    place: Any
    expiry: Any
    summary: str
    open: bool  # the "where and when" details have an error: show them
    icon: str = ""


@dataclass(frozen=True)
class ToolRow:
    tool: ToolLine
    buy: Any


@dataclass(frozen=True)
class Section:
    """A titled run of rows (an aisle, or a planned recipe with its tools)."""

    title: str
    rows: list[Row]
    tools: list[ToolRow]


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
    """Rows start unticked: the user ticks what is in the basket."""
    return forms.BooleanField(label=label, required=False, initial=False)


class ShoppingForm(forms.Form):
    """The grocery checklist: tick what was bought, edit it on the spot, save once.

    Field names come from each line's identity, never from its position or language.
    """

    lines = forms.CharField(required=False, widget=forms.HiddenInput())

    def __init__(
        self,
        *args: Any,
        grocery: GroceryList,
        group: str = DEFAULT_GROUP,
        panel: GroceryFilter | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.grocery = grocery
        self.panel = panel or GroceryFilter(group=group)
        self.group = group if group in GROUPS else DEFAULT_GROUP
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
        for tool in grocery.tools:
            self.fields[f"buy_{self.tool_key(tool)}"] = _ticked(_("I own it now"))

    @staticmethod
    def tool_key(tool: ToolLine) -> str:
        return f"t_{field_key(tool.token)}"

    @property
    def ingredient_lines(self) -> tuple[GroceryLine, ...]:
        return (*self.grocery.ingredients, *self.grocery.running_out)

    def _summary(self, key: str, suggestion: Suggestion) -> str:
        """The place and expiry that will be used, in words ("Pantry · expires 1 Dec 2027")."""
        place = str(self[f"place_{key}"].value() or suggestion.location.value)
        label = str(dict(LOCATION_CHOICES).get(place, place))
        value = self[f"expiry_{key}"].value()
        try:
            expiry = value if isinstance(value, date) else date.fromisoformat(str(value))
        except ValueError:
            return label
        text = gettext("expires %(date)s") % {"date": date_format(expiry, "j M Y")}
        return f"{label} · {text}"

    def _row(
        self, label: str, hint: str, key: str, amount_name: str, unit: str, suggestion: Suggestion
    ) -> Row:
        return Row(
            label=label,
            hint=hint,
            buy=self[f"buy_{key}"],
            amount=self[amount_name] if amount_name in self.fields else None,
            unit=unit,
            place=self[f"place_{key}"],
            expiry=self[f"expiry_{key}"],
            summary=self._summary(key, suggestion),
            open=bool(self[f"place_{key}"].errors or self[f"expiry_{key}"].errors),
        )

    @staticmethod
    def _hint(names: tuple[str, ...], *, also: bool = False) -> str:
        if not names:
            return ""
        joined = ", ".join(names)
        return (
            gettext("also for %(names)s") % {"names": joined}
            if also
            else (gettext("for %(names)s") % {"names": joined})
        )

    def _ingredient_row(self, line: GroceryLine, under: str | None = None) -> Row:
        key = field_key(line.key)
        others = tuple(name for name in line.needed_for if name != under)
        hint = self._hint(others, also=under is not None)
        if line.text:
            needed = gettext("%(amount)s needed") % {"amount": line.text}
            hint = f"{needed} · {hint}" if hint else needed
        unit = str(_UNIT_NAMES.get(str(line.item.unit), line.item.unit))
        row = self._row(line.label, hint, key, f"amount_{key}", unit, line.suggestion)
        return replace(row, icon=icon_for_food(line.item))

    @property
    def running_out_rows(self) -> list[Row]:
        if not self.panel.shows("running"):
            return []
        return [
            self._ingredient_row(line)
            for line in self.grocery.running_out
            if self.panel.matches(line.label)
        ]

    @property
    def tool_rows(self) -> list[ToolRow]:
        if not self.panel.shows("tools"):
            return []
        return [
            ToolRow(tool, self[f"buy_{self.tool_key(tool)}"])
            for tool in self.grocery.tools
            if self.panel.matches(tool.label)
        ]

    def _tool_rows_of(self, tools: tuple[ToolLine, ...]) -> list[ToolRow]:
        return [
            ToolRow(t, self[f"buy_{self.tool_key(t)}"])
            for t in tools
            if self.panel.matches(t.label)
        ]

    def _kept(self, lines: tuple[GroceryLine, ...], under: str | None = None) -> list[Row]:
        return [
            self._ingredient_row(line, under=under)
            for line in lines
            if self.panel.matches(line.label)
        ]

    @property
    def sections(self) -> list[Section]:
        """The "to buy" rows (and, by recipe, the tools) laid out for the chosen grouping."""
        if not self.panel.shows("buy"):
            return []
        if self.group == "recipe":
            sections = [
                Section(
                    group.title,
                    self._kept(group.lines, under=group.title),
                    self._tool_rows_of(group.tools),
                )
                for group in by_recipe(self.grocery)
            ]
        else:
            sections = [
                Section(group.label, self._kept(group.lines), [])
                for group in by_aisle(self.grocery)
            ]
        return [section for section in sections if section.rows or section.tools]

    @property
    def counts(self) -> GroceryCounts:
        """How many lines each part holds, how many show now, and how many there are."""
        parts = {
            "buy": len(self.grocery.ingredients),
            "running": len(self.grocery.running_out),
            "tools": len(self.grocery.tools),
        }
        shown = (
            sum(len(s.rows) for s in self.sections)
            + len(self.running_out_rows)
            + (len(self.tool_rows) if self.group != "recipe" else 0)
            + sum(len(s.tools) for s in self.sections)
        )
        return GroceryCounts(parts, shown, sum(parts.values()))

    def full_clean(self) -> None:
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["aria-invalid"] = "true"

    @property
    def error_links(self) -> list[tuple[str, str, str]]:
        """One (field id, line label, message) per field error, for links in the summary."""
        labels = {field_key(line.key): line.label for line in self.ingredient_lines}
        links: list[tuple[str, str, str]] = []
        for name, errors in self.errors.items():
            if name not in self.fields:
                continue
            owner = labels.get(name.split("_", 1)[1], "") or str(self[name].label)
            links.extend((self[name].auto_id, owner, str(message)) for message in errors)
        return links

    def _forget_unticked_rows(self, cleaned: dict[str, Any]) -> None:
        """A row that is not ticked is not applied, so a typo in it must not block the save."""
        rows = [field_key(line.key) for line in self.ingredient_lines]
        for key in rows:
            if cleaned.get(f"buy_{key}"):
                continue
            for prefix in ("amount", "portions", "place", "expiry"):
                self.errors.pop(f"{prefix}_{key}", None)

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        self._forget_unticked_rows(cleaned)
        ticked = False
        for line in self.ingredient_lines:
            k = field_key(line.key)
            if not cleaned.get(f"buy_{k}"):
                continue
            ticked = True
            name = f"amount_{k}"
            if name in self.fields and not cleaned.get(name) and name not in self.errors:
                self.add_error(name, _("Give an amount."))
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
        tools = tuple(t.token for t in self.grocery.tools if data.get(f"buy_{self.tool_key(t)}"))
        return ShoppingInput(tuple(ingredients), tools)


class ManualItemForm(forms.Form):
    """Add one item by hand: a name, and optionally a quantity and a unit."""

    name = forms.CharField(
        label=_("What do you need?"),
        max_length=MAX_NAME_LENGTH,
        strip=True,
        error_messages={"required": _("Enter what you need.")},
    )
    quantity = forms.CharField(
        label=_("Quantity (optional)"), max_length=MAX_QUANTITY_LENGTH, required=False
    )
    unit = forms.CharField(label=_("Unit (optional)"), max_length=MAX_UNIT_LENGTH, required=False)
