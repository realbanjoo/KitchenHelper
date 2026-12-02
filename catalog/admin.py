"""Admin site tools for the catalog: edit, export, import and fetch from the catalog source."""

from collections.abc import Callable, Sequence
from typing import Any

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db.models import Model, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from catalog import curation_views
from catalog.csv_io import (
    CatalogFileError,
    FoodRow,
    ParseResult,
    ToolRow,
    decode_upload,
    export_foods,
    export_tools,
    parse_foods,
    parse_tools,
)
from catalog.forms import CatalogImportForm
from catalog.github_source import CatalogFetchError, source_from_settings
from catalog.models import Food, Tool
from catalog.seeding import seed_catalog
from catalog.services import (
    ApplyResult,
    apply_foods,
    apply_tools,
    food_is_used,
    food_rows_from_db,
    tool_rows_from_db,
)


def _require_admin(request: HttpRequest) -> None:
    if not request.user.is_superuser:
        raise PermissionDenied


class CatalogAdmin(admin.ModelAdmin):
    """Shared behaviour of the food and tool pages (admins only for the file tools)."""

    change_list_template = "catalog/change_list_with_import.html"
    actions = ["export_selected_csv"]
    search_fields = ("key", "name_en", "name_fr")

    # Filled in by the subclasses.
    kind_label = ""
    parse: Callable[[str], ParseResult[Any]]
    apply: Callable[..., ApplyResult]
    export: Callable[[QuerySet[Any]], str]
    filename = "catalog.csv"

    def has_manage_permission(self, request: HttpRequest) -> bool:
        return bool(request.user.is_superuser)

    def get_readonly_fields(
        self, request: HttpRequest, obj: Model | None = None
    ) -> list[str] | tuple[str, ...]:
        return ("key",) if obj is not None else ()

    def get_urls(self) -> list[URLPattern]:
        name = self.model._meta.model_name
        extra = [
            path(
                "import-csv/",
                self.admin_site.admin_view(self.import_csv_view),
                name=f"catalog_{name}_import_csv",
            ),
            path(
                "fetch-github/",
                self.admin_site.admin_view(self.fetch_view),
                name=f"catalog_{name}_fetch_github",
            ),
        ]
        return extra + super().get_urls()

    @admin.action(description=gettext_lazy("Export selected as CSV"), permissions=["manage"])
    def export_selected_csv(self, request: HttpRequest, queryset: QuerySet[Any]) -> HttpResponse:
        response = HttpResponse(self.export(queryset), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{self.filename}"'
        return response

    def import_csv_view(self, request: HttpRequest) -> HttpResponse:
        _require_admin(request)
        form = CatalogImportForm(request.POST or None, request.FILES or None)
        context: dict[str, Any] = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": _("Import %(kind)s from a CSV file") % {"kind": self.kind_label},
            "form": form,
        }
        if request.method == "POST" and form.is_valid():
            self._handle_upload(request, form, context)
            if context.get("applied"):
                return HttpResponseRedirect(self._changelist_url())
        return TemplateResponse(request, "catalog/import_catalog.html", context)

    def _handle_upload(
        self, request: HttpRequest, form: CatalogImportForm, context: dict[str, Any]
    ) -> None:
        try:
            parsed = self.parse(decode_upload(form.cleaned_data["file"].read()))
        except CatalogFileError as error:
            form.add_error("file", str(error))
            return
        context["errors"] = parsed.errors
        if parsed.errors:
            return  # a file with problems changes nothing, not even its good rows
        existing = self._existing_keys([row.key for row in parsed.rows])
        context["preview"] = {
            "new": sum(1 for row in parsed.rows if row.key not in existing),
            "existing": sum(1 for row in parsed.rows if row.key in existing),
        }
        if "import" not in request.POST:
            return  # "Check the file" (also what Enter does): never changes anything
        result = self.apply(parsed.rows, update_existing=form.cleaned_data["update_existing"])
        messages.success(
            request,
            _("%(created)d created, %(updated)d updated, %(skipped)d left as they were.")
            % {"created": result.created, "updated": result.updated, "skipped": result.skipped},
        )
        context["applied"] = True

    def _existing_keys(self, keys: list[str]) -> set[str]:
        return set(self.model.objects.filter(key__in=keys).values_list("key", flat=True))

    def fetch_view(self, request: HttpRequest) -> HttpResponse:
        _require_admin(request)
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        try:
            source = source_from_settings()
        except CatalogFetchError as error:
            messages.error(request, str(error))
        else:
            if source is None:
                messages.warning(request, _("Seeding skipped: no catalog source configured."))
            else:
                report = seed_catalog(source)
                level = messages.ERROR if report.failure else messages.SUCCESS
                messages.add_message(request, level, "\n".join(report.lines()))
        return HttpResponseRedirect(self._changelist_url())

    def _changelist_url(self) -> str:
        name = self.model._meta.model_name
        return reverse(f"admin:catalog_{name}_changelist")


def _curation_urls(site: admin.AdminSite) -> list[URLPattern]:
    """Curation pages: review, promote and merge what households created."""
    wrap = site.admin_view
    return [
        path("curation/", wrap(curation_views.curation_list), name="catalog_curation"),
        path(
            "curation/food/<int:pk>/promote/",
            wrap(curation_views.promote_food),
            name="catalog_curation_promote_food",
        ),
        path(
            "curation/food/<int:pk>/merge/",
            wrap(curation_views.merge_food),
            name="catalog_curation_merge_food",
        ),
        path(
            "curation/recipe/<int:pk>/promote/",
            wrap(curation_views.promote_recipe),
            name="catalog_curation_promote_recipe",
        ),
        path(
            "curation/tool/promote/",
            wrap(curation_views.promote_tool),
            name="catalog_curation_promote_tool",
        ),
    ]


@admin.register(Food)
class FoodAdmin(CatalogAdmin):
    kind_label = gettext_lazy("foods")  # type: ignore[assignment]
    filename = "foods.csv"
    list_display = (
        "key",
        "name_en",
        "name_fr",
        "measure_type",
        "unit",
        "default_location",
        "default_shelf_life_days",
        "always_available",
        "aisle",
        "essential",
    )
    list_filter = ("measure_type", "default_location", "always_available", "aisle", "essential")
    ordering = ("key",)
    exclude = ("household",)

    def get_urls(self) -> list[URLPattern]:
        return _curation_urls(self.admin_site) + super().get_urls()

    def get_queryset(self, request: HttpRequest) -> QuerySet[Food]:
        """Only catalog foods: a household's own foods are not the admin's to edit here."""
        return super().get_queryset(request).filter(household__isnull=True)

    def get_readonly_fields(
        self, request: HttpRequest, obj: Model | None = None
    ) -> list[str] | tuple[str, ...]:
        """A food in use keeps its measure: changing it would reinterpret stock and recipes."""
        fields = list(super().get_readonly_fields(request, obj))
        if isinstance(obj, Food) and food_is_used(obj):
            fields += ["measure_type", "unit", "always_available"]
        return fields

    @staticmethod
    def parse(text: str) -> ParseResult[FoodRow]:
        return parse_foods(text)

    @staticmethod
    def apply(rows: Sequence[FoodRow], *, update_existing: bool) -> ApplyResult:
        return apply_foods(rows, update_existing=update_existing)

    @staticmethod
    def export(queryset: QuerySet[Food]) -> str:
        return export_foods(food_rows_from_db(queryset))


@admin.register(Tool)
class ToolAdmin(CatalogAdmin):
    kind_label = gettext_lazy("tools")  # type: ignore[assignment]
    filename = "tools.csv"
    list_display = ("key", "name_en", "name_fr")
    ordering = ("key",)

    @staticmethod
    def parse(text: str) -> ParseResult[ToolRow]:
        return parse_tools(text)

    @staticmethod
    def apply(rows: Sequence[ToolRow], *, update_existing: bool) -> ApplyResult:
        return apply_tools(rows, update_existing=update_existing)

    @staticmethod
    def export(queryset: QuerySet[Tool]) -> str:
        return export_tools(tool_rows_from_db(queryset))
