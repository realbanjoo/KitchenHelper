"""Forms for planning an item. The fields depend on the kind of item."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from plans.models import MAX_NOTE_LENGTH, MAX_PORTIONS, MAX_TITLE_LENGTH, Kind, PlanEntry
from plans.services import EntryInput

RECIPE_KINDS = (Kind.COOK, Kind.PREP)


class EntryForm(forms.Form):
    """One planned item: a recipe, portions and a note."""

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

    def to_input(self) -> EntryInput:
        data = self.cleaned_data
        return EntryInput(
            kind=self.kind,
            servings=data.get("servings") or 1,
            recipe_name=data.get("recipe_name", ""),
            note=data.get("note", ""),
        )


def initial_for(entry: PlanEntry) -> dict[str, Any]:
    """The values to show when changing a saved item."""
    return {
        "recipe_name": entry.title,
        "servings": entry.servings,
        "note": entry.note,
    }
