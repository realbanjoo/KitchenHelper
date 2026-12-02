"""Forms for writing a recipe: a header plus repeating rows for food lines, steps and tools.

Rows are typed by name (with suggestions), not picked by id. A row left completely empty is
ignored, so a form can always show a few spare rows. The rules themselves live in services.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django import forms
from django.forms import BaseFormSet, formset_factory
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from catalog.models import Food, Tool, visible_foods
from inventory.models import OwnedTool
from recipes.models import Recipe
from recipes.scaling import MAX_SERVINGS
from recipes.services import (
    MAX_FOOD_LINES,
    MAX_KEEPS_DAYS,
    MAX_MEASURE_LENGTH,
    MAX_MINUTES,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_STEP_TEXT,
    MAX_STEPS,
    MAX_TOOL_LINES,
    IngredientInput,
    RecipeInput,
    StepInput,
    ToolInput,
)

NEW_INGREDIENT_ROWS = 6
NEW_STEP_ROWS = 3
NEW_TOOL_ROWS = 2
EDIT_EXTRA_INGREDIENT_ROWS = 2
EDIT_EXTRA_STEP_ROWS = 1
EDIT_EXTRA_TOOL_ROWS = 1
MAX_DIGITS = 10
DECIMAL_PLACES = 3
MIN_AMOUNT = Decimal("0.001")

ING_PREFIX = "ing"
STEP_PREFIX = "step"
TOOL_PREFIX = "tool"


def _amount_field(label: Any) -> forms.DecimalField:
    return forms.DecimalField(
        label=label,
        required=False,
        localize=True,
        min_value=MIN_AMOUNT,
        max_digits=MAX_DIGITS,
        decimal_places=DECIMAL_PLACES,
        widget=forms.TextInput(
            attrs={"inputmode": "decimal", "autocomplete": "off", "enterkeyhint": "next"}
        ),
    )


def _minutes_field(label: Any, maximum: int) -> forms.IntegerField:
    return forms.IntegerField(
        label=label,
        required=False,
        min_value=0,
        max_value=maximum,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
    )


class RecipeForm(forms.Form):
    """Name, servings and times."""

    name = forms.CharField(label=_("Name"), max_length=MAX_NAME_LENGTH)
    servings = forms.IntegerField(
        label=_("Servings"),
        min_value=1,
        max_value=MAX_SERVINGS,
        initial=4,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
    )
    prep_minutes = _minutes_field(_("Preparation (minutes)"), MAX_MINUTES)
    cook_minutes = _minutes_field(_("Cooking (minutes)"), MAX_MINUTES)
    keeps_days = _minutes_field(_("Keeps (days)"), MAX_KEEPS_DAYS)
    output_food = forms.CharField(
        label=_("Makes (a food)"),
        required=False,
        max_length=MAX_NAME_LENGTH,
        help_text=_("Leave empty for a dish named like the recipe."),
        widget=forms.TextInput(attrs={"list": "food-names", "autocomplete": "off"}),
    )
    output_amount = _amount_field(_("Amount made (in the unit of that food)"))


class IngredientRowForm(forms.Form):
    """One food line: a name, an amount in the food's own unit, optional extras."""

    food = forms.CharField(
        label=_("Food"),
        required=False,
        max_length=MAX_NAME_LENGTH,
        widget=forms.TextInput(attrs={"list": "food-names", "autocomplete": "off"}),
    )
    amount = _amount_field(_("Amount"))
    measure_quantity = _amount_field(_("Shown as"))
    measure_name = forms.CharField(
        label=_("Measure"), required=False, max_length=MAX_MEASURE_LENGTH
    )
    note = forms.CharField(label=_("Note"), required=False, max_length=MAX_NOTE_LENGTH)

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        if cleaned.get("food"):
            return cleaned
        others = ("amount", "measure_quantity", "measure_name", "note")
        if not self.errors and any(cleaned.get(name) for name in others):
            self.add_error("food", _("Name a food."))
        return cleaned


class StepRowForm(forms.Form):
    text = forms.CharField(
        label=_("Step"),
        required=False,
        max_length=MAX_STEP_TEXT,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class ToolRowForm(forms.Form):
    tool = forms.CharField(
        label=_("Tool"),
        required=False,
        max_length=MAX_NAME_LENGTH,
        widget=forms.TextInput(attrs={"list": "tool-names", "autocomplete": "off"}),
    )
    required = forms.BooleanField(label=_("Needed"), required=False, initial=True)

    def has_changed(self) -> bool:
        """A row with no tool name is blank, whatever its checkbox says."""
        return bool(self.data.get(self.add_prefix("tool"), "").strip())


MAX_ROWS_SLACK = 20  # beyond the service limits, so the service can give the friendly message


def _factory(form: type[forms.Form], extra: int, limit: int) -> type[BaseFormSet[Any]]:
    """A formset that refuses forged row counts instead of building thousands of forms."""
    cap = limit + MAX_ROWS_SLACK
    return formset_factory(form, extra=extra, max_num=cap, absolute_max=cap)


def ingredient_formset(
    data: Any = None,
    *,
    initial: Sequence[Mapping[str, Any]] | None = None,
    extra: int | None = None,
) -> BaseFormSet[Any]:
    rows = NEW_INGREDIENT_ROWS if extra is None else extra
    return _factory(IngredientRowForm, rows, MAX_FOOD_LINES)(
        data, initial=initial, prefix=ING_PREFIX
    )


def step_formset(
    data: Any = None,
    *,
    initial: Sequence[Mapping[str, Any]] | None = None,
    extra: int | None = None,
) -> BaseFormSet[Any]:
    rows = NEW_STEP_ROWS if extra is None else extra
    return _factory(StepRowForm, rows, MAX_STEPS)(data, initial=initial, prefix=STEP_PREFIX)


def tool_formset(
    data: Any = None,
    *,
    initial: Sequence[Mapping[str, Any]] | None = None,
    extra: int | None = None,
) -> BaseFormSet[Any]:
    rows = NEW_TOOL_ROWS if extra is None else extra
    return _factory(ToolRowForm, rows, MAX_TOOL_LINES)(data, initial=initial, prefix=TOOL_PREFIX)


# --- Between forms and the service -----------------------------------------------------------


def _tidy(value: Decimal | None) -> Decimal | None:
    """Drop trailing zeros so 250.000 shows as 250 and 1.500 as 1.5."""
    if value is None:
        return None
    return value.quantize(Decimal(1)) if value == value.to_integral_value() else value.normalize()


def recipe_input(
    header: forms.Form,
    ingredients: BaseFormSet[Any],
    steps: BaseFormSet[Any],
    tools: BaseFormSet[Any],
) -> RecipeInput:
    """The service input for forms that all validated. Blank rows are left out."""
    head = header.cleaned_data
    lines = tuple(
        IngredientInput(
            food=row["food"],
            amount=row.get("amount"),
            measure_quantity=row.get("measure_quantity"),
            measure_name=row.get("measure_name", ""),
            note=row.get("note", ""),
        )
        for row in (form.cleaned_data for form in ingredients.forms)
        if row.get("food")
    )
    texts = tuple(
        StepInput(row["text"])
        for row in (form.cleaned_data for form in steps.forms)
        if row.get("text")
    )
    tool_lines = tuple(
        ToolInput(row["tool"], bool(row.get("required")))
        for row in (form.cleaned_data for form in tools.forms)
        if row.get("tool")
    )
    return RecipeInput(
        name=head["name"],
        servings=head["servings"],
        prep_minutes=head.get("prep_minutes"),
        cook_minutes=head.get("cook_minutes"),
        keeps_days=head.get("keeps_days"),
        output_food=head.get("output_food") or "",
        output_amount=head.get("output_amount"),
        ingredients=lines,
        steps=texts,
        tools=tool_lines,
    )


def forms_for(
    recipe: Recipe,
) -> tuple[RecipeForm, BaseFormSet[Any], BaseFormSet[Any], BaseFormSet[Any]]:
    """Forms filled in from a saved custom recipe, with a few spare rows."""
    language = translation.get_language()
    header = RecipeForm(
        initial={
            "name": recipe.name_en or recipe.name_fr,
            "servings": recipe.servings,
            "prep_minutes": recipe.prep_minutes,
            "cook_minutes": recipe.cook_minutes,
            "keeps_days": recipe.keeps_days,
            "output_food": recipe.output_food.name_for(language),
            "output_amount": _tidy(recipe.output_amount),
        }
    )
    lines = [
        {
            "food": line.food.name_for(language),
            "amount": _tidy(line.quantity),
            "measure_quantity": _tidy(line.measure_quantity),
            "measure_name": line.measure_en or line.measure_fr,
            "note": line.note_en or line.note_fr,
        }
        for line in recipe.ingredients.select_related("food").order_by("position")
    ]
    texts = [{"text": step.text_en or step.text_fr} for step in recipe.steps.order_by("position")]
    needs = [
        {
            "tool": row.tool.name_for(language) if row.tool is not None else row.custom_name,
            "required": row.required,
        }
        for row in recipe.tools.select_related("tool").order_by("id")
    ]
    return (
        header,
        ingredient_formset(initial=lines, extra=EDIT_EXTRA_INGREDIENT_ROWS),
        step_formset(initial=texts, extra=EDIT_EXTRA_STEP_ROWS),
        tool_formset(initial=needs, extra=EDIT_EXTRA_TOOL_ROWS),
    )


@dataclass(frozen=True)
class Suggestions:
    """Names offered while typing, in the active language."""

    foods: tuple[str, ...]
    tools: tuple[str, ...]


def suggestions_for(household: Any) -> Suggestions:
    language = translation.get_language()
    foods = {item.name_for(language) for item in Food.objects.filter(visible_foods(household))}
    tools = {item.name_for(language) for item in Tool.objects.all()}
    tools.update(
        OwnedTool.objects.filter(household=household)
        .exclude(custom_name="")
        .values_list("custom_name", flat=True)
    )
    return Suggestions(
        foods=tuple(sorted(foods, key=str.casefold)),
        tools=tuple(sorted(tools, key=str.casefold)),
    )
