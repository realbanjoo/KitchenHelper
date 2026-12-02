"""Admin pages for the shared catalog recipes. Household recipes are written in the app."""

from typing import Any

from django import forms
from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext as _

from catalog.measures import MeasureType
from catalog.models import Food
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool


class CatalogRecipeForm(forms.ModelForm):
    """A shared recipe needs a key and both names (the database insists on it)."""

    class Meta:
        model = Recipe
        fields = (
            "key",
            "name_en",
            "name_fr",
            "servings",
            "prep_minutes",
            "cook_minutes",
            "keeps_days",
            "output_food",
            "output_amount",
        )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for name in ("key", "name_en", "name_fr"):
            self.fields[name].required = True
        output = self.fields["output_food"]
        if isinstance(output, forms.ModelChoiceField):  # a catalog recipe makes a catalog food
            output.queryset = Food.objects.filter(
                household__isnull=True, always_available=False
            ).exclude(measure_type="level")


class IngredientLineForm(forms.ModelForm):
    """A catalog food, with an amount that fits how that food is measured."""

    class Meta:
        model = RecipeIngredient
        fields = (
            "position",
            "food",
            "quantity",
            "measure_quantity",
            "measure_en",
            "measure_fr",
            "note_en",
            "note_fr",
        )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        field = self.fields["food"]
        field.required = True
        if isinstance(field, forms.ModelChoiceField):  # catalog recipes use catalog foods only
            field.queryset = Food.objects.filter(household__isnull=True)

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        food = cleaned.get("food")
        if food is None:
            return cleaned
        quantity = cleaned.get("quantity")
        if food.measure_type == MeasureType.LEVEL:
            if quantity is not None:
                self.add_error("quantity", _("This food is measured by feel: no amount."))
        elif quantity is None or quantity <= 0:
            self.add_error("quantity", _("Give an amount greater than zero."))
        measure = cleaned.get("measure_quantity")
        named = bool(cleaned.get("measure_en") or cleaned.get("measure_fr"))
        if measure is not None and measure <= 0:
            self.add_error("measure_quantity", _("The measure amount must be greater than zero."))
        elif (measure is None) == named:
            self.add_error(
                "measure_quantity",
                _("A display measure needs both an amount and a name (for example 3 pots)."),
            )
        return cleaned


class ToolLineForm(forms.ModelForm):
    class Meta:
        model = RecipeTool
        fields = ("tool", "required")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["tool"].required = True


class IngredientLineInline(admin.TabularInline):
    model = RecipeIngredient
    form = IngredientLineForm
    extra = 0
    autocomplete_fields = ("food",)


class StepInline(admin.TabularInline):
    model = RecipeStep
    extra = 0


class ToolInline(admin.TabularInline):
    model = RecipeTool
    form = ToolLineForm
    extra = 0
    autocomplete_fields = ("tool",)


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    form = CatalogRecipeForm
    list_display = ("key", "name_en", "name_fr", "servings")
    search_fields = ("key", "name_en", "name_fr")
    inlines = (IngredientLineInline, StepInline, ToolInline)

    def get_queryset(self, request: HttpRequest) -> QuerySet[Recipe]:
        """Only shared recipes: a household's own recipes are private to its members."""
        return super().get_queryset(request).filter(household__isnull=True)

    def has_module_permission(self, request: HttpRequest) -> bool:
        return bool(request.user.is_superuser)

    def has_view_permission(self, request: HttpRequest, obj: Recipe | None = None) -> bool:
        return bool(request.user.is_superuser)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return bool(request.user.is_superuser)

    def has_change_permission(self, request: HttpRequest, obj: Recipe | None = None) -> bool:
        return bool(request.user.is_superuser)

    def has_delete_permission(self, request: HttpRequest, obj: Recipe | None = None) -> bool:
        return bool(request.user.is_superuser)
