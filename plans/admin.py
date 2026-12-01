"""Read-only admin list of plan items, for support. Households manage their plan in the app."""

from django.contrib import admin
from django.http import HttpRequest

from plans.models import PlanEntry


@admin.register(PlanEntry)
class PlanEntryAdmin(admin.ModelAdmin):
    list_display = ("title", "household", "kind", "servings", "status", "created_at")
    list_filter = ("kind", "status")
    list_select_related = ("household",)
    search_fields = ("title", "household__name")
    readonly_fields = [field.name for field in PlanEntry._meta.fields]

    def has_module_permission(self, request: HttpRequest) -> bool:
        return bool(request.user.is_superuser)

    def has_view_permission(self, request: HttpRequest, obj: PlanEntry | None = None) -> bool:
        return bool(request.user.is_superuser)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: PlanEntry | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: PlanEntry | None = None) -> bool:
        return False
