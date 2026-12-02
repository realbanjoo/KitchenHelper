"""Admin site pages for the inventory: admins see everything, the history is read-only."""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from inventory.models import OwnedTool, StockEvent, StockItem


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "household",
        "amount",
        "level",
        "location",
        "expiry_date",
    )
    list_filter = ("location", "household")
    search_fields = ("food__name_en", "food__name_fr")
    list_select_related = ("household", "food")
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


@admin.register(OwnedTool)
class OwnedToolAdmin(admin.ModelAdmin):
    list_display = ("__str__", "household")
    list_filter = ("household",)
    list_select_related = ("household", "tool")
