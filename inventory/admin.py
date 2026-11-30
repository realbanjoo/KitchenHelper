"""Admin site pages for the inventory: admins see everything, the history is read-only."""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from inventory.models import CustomIngredient, KnownDish, OwnedTool, StockEvent, StockItem


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "household",
        "kind",
        "amount",
        "level",
        "location",
        "expiry_date",
    )
    list_filter = ("kind", "location", "household")
    search_fields = (
        "name",
        "ingredient__name_en",
        "ingredient__name_fr",
        "custom_ingredient__name",
    )
    list_select_related = ("household", "ingredient", "custom_ingredient")
    ordering = ("expiry_date",)


@admin.register(StockEvent)
class StockEventAdmin(admin.ModelAdmin):
    """A log: nothing in it can be added, changed or removed here."""

    list_display = (
        "created_at",
        "kind",
        "item_name",
        "amount",
        "level",
        "reason",
        "household",
        "actor",
    )
    list_filter = ("kind", "reason", "household")
    search_fields = ("item_name",)
    list_select_related = ("household", "actor")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(CustomIngredient)
class CustomIngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "household", "measure_type", "unit")
    list_filter = ("measure_type", "household")
    search_fields = ("name",)
    list_select_related = ("household",)


@admin.register(OwnedTool)
class OwnedToolAdmin(admin.ModelAdmin):
    list_display = ("__str__", "household")
    list_filter = ("household",)
    list_select_related = ("household", "tool")


@admin.register(KnownDish)
class KnownDishAdmin(admin.ModelAdmin):
    list_display = ("name", "household", "last_used")
    list_filter = ("household",)
    search_fields = ("name",)
    list_select_related = ("household",)
