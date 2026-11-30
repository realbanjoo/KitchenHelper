"""Admin pages for the shared catalog recipes. Household recipes are written in the app, not here."""

from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool


class IngredientLineInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 0
    # Catalog recipes only use catalog ingredients, so the household-only field is not offered.
    exclude = ("custom_ingredient",)
    autocomplete_fields = ("ingredient",)


class StepInline(admin.TabularInline):
    model = RecipeStep
    extra = 0


class ToolInline(admin.TabularInline):
    model = RecipeTool
    extra = 0
    exclude = ("custom_name",)
    autocomplete_fields = ("tool",)


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ("key", "name_en", "name_fr", "servings")
    search_fields = ("key", "name_en", "name_fr")
    exclude = ("household",)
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
