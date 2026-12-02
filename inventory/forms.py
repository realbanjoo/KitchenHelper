"""Forms for stock entries. Amounts accept a decimal comma in French."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from django import forms
from django.utils.translation import gettext_lazy as _

from catalog.measures import UNIT_FOR, Level, MeasureType, StorageLocation
from catalog.models import Aisle
from inventory.defaults import Suggestion, level_label
from inventory.models import DiscardReason

if TYPE_CHECKING:  # a development-only package: never import it at runtime
    from django_stubs_ext import StrOrPromise

MAX_DIGITS = 10
DECIMAL_PLACES = 3
MIN_AMOUNT = Decimal("0.001")
LOCATION_CHOICES = [
    (StorageLocation.FRIDGE.value, _("Fridge")),
    (StorageLocation.FREEZER.value, _("Freezer")),
    (StorageLocation.CELLAR.value, _("Cellar")),
    (StorageLocation.PANTRY.value, _("Pantry")),
]
LEVEL_CHOICES = [(level.value, level_label(level)) for level in Level]
TYPE_CHOICES = [
    (MeasureType.WEIGHT.value, _("By weight (grams)")),
    (MeasureType.VOLUME.value, _("By volume (millilitres)")),
    (MeasureType.COUNT.value, _("Whole items")),
    (MeasureType.LEVEL.value, _("By feel: full, a bit left, out")),
]


def amount_field(label: StrOrPromise, *, required: bool = True) -> forms.DecimalField:
    return forms.DecimalField(
        label=label,
        required=required,
        localize=True,
        min_value=MIN_AMOUNT,
        max_digits=MAX_DIGITS,
        decimal_places=DECIMAL_PLACES,
        widget=forms.TextInput(
            attrs={"inputmode": "decimal", "autocomplete": "off", "enterkeyhint": "done"}
        ),
    )


EXPIRES_LABEL = _("Expires")
WHERE_LABEL = _("Where")


def _date_field(label: StrOrPromise = EXPIRES_LABEL) -> forms.DateField:
    return forms.DateField(
        label=label,
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


def _location_field(label: StrOrPromise = WHERE_LABEL) -> forms.ChoiceField:
    return forms.ChoiceField(label=label, choices=LOCATION_CHOICES)


class StockEntryForm(forms.Form):
    """Amount (or level), place and expiry for a stock line, plus a note when editing."""

    def __init__(
        self,
        *args: Any,
        measure_type: MeasureType,
        include_note: bool = False,
        initial_from: Suggestion | None = None,
        unit_label: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.measure_type = measure_type
        if measure_type is MeasureType.LEVEL:
            self.fields["level"] = forms.ChoiceField(
                label=_("How much is left"), choices=LEVEL_CHOICES
            )
        else:
            unit = unit_label or UNIT_FOR[measure_type]
            self.fields["amount"] = amount_field(_("Amount (%(unit)s)") % {"unit": unit})
        self.fields["location"] = _location_field()
        self.fields["expiry_date"] = _date_field()
        if include_note:
            self.fields["note"] = forms.CharField(label=_("Note"), required=False, max_length=200)
        if initial_from is not None:
            self.initial = self._initial(initial_from)

    def _initial(self, suggestion: Suggestion) -> dict[str, object]:
        values: dict[str, object] = {
            "location": suggestion.location.value,
            "expiry_date": suggestion.expiry,
        }
        if self.measure_type is MeasureType.LEVEL:
            values["level"] = suggestion.level.value if suggestion.level else Level.FULL.value
        else:
            values["amount"] = suggestion.amount
        return {key: values[key] for key in self.fields if key in values}

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        cleaned["level"] = Level(cleaned["level"]) if cleaned.get("level") else None
        cleaned.setdefault("amount", None)
        return dict(cleaned)


class UseForm(forms.Form):
    """How much was used. A level item needs no input: it steps down one level."""

    def __init__(
        self, *args: Any, measure_type: MeasureType, unit_label: str | None = None, **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        if measure_type is not MeasureType.LEVEL:
            unit = unit_label or UNIT_FOR[measure_type]
            self.fields["amount"] = amount_field(_("Amount used (%(unit)s)") % {"unit": unit})


class MoveForm(forms.Form):
    """New place and date; optionally only some of the amount."""

    def __init__(self, *args: Any, measure_type: MeasureType, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["location"] = _location_field(_("Move to"))
        self.fields["expiry_date"] = _date_field(_("New expiry date"))
        if measure_type is not MeasureType.LEVEL:
            self.fields["portions"] = amount_field(
                _("How much to move (empty = all)"), required=False
            )

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        cleaned.setdefault("portions", None)
        return dict(cleaned)


class DiscardForm(forms.Form):
    reason = forms.ChoiceField(
        label=_("Why? (optional)"),
        required=False,
        choices=[("", _("No reason")), *DiscardReason.choices],
    )


class DishForm(forms.Form):
    """A bought or hand-entered dish, counted in portions."""

    name = forms.CharField(label=_("Dish"), max_length=120, strip=True)
    portions = amount_field(_("Portions"))
    location = _location_field()
    expiry_date = _date_field()

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["location"] = _location_field()


class FoodForm(forms.Form):
    """A food of the household's own ("not in the list"): a name and how it is measured."""

    name = forms.CharField(label=_("Name"), max_length=120, strip=True)
    measure_type = forms.ChoiceField(label=_("Measured"), choices=TYPE_CHOICES)
    default_location = _location_field(_("Usually kept"))
    shelf_life_days = forms.IntegerField(
        label=_("Usually lasts (days)"), required=False, min_value=1, max_value=36500
    )
    aisle = forms.ChoiceField(
        label=_("Aisle"), choices=Aisle.choices, initial=Aisle.OTHER, required=False
    )

    def clean_measure_type(self) -> MeasureType:
        return MeasureType(self.cleaned_data["measure_type"])


class MatchAnswerForm(forms.Form):
    """A member's answer about one of their own foods: which catalog food it is, and a conversion
    when the unit differs."""

    food = forms.IntegerField(min_value=1)
    target = forms.IntegerField(min_value=1, required=False)
    factor = forms.DecimalField(
        required=False, localize=True, min_value=MIN_AMOUNT, max_digits=14, decimal_places=6
    )

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        return dict(cleaned)
