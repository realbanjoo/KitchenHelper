"""Admin-only pages to review, promote and merge what households created themselves."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.translation import gettext as _

from catalog import curation
from catalog.curation import CurationError, CurationPreview
from catalog.curation_queries import custom_food_groups, custom_recipes, custom_tool_names
from catalog.forms import MergeFoodForm, PromoteFoodForm, PromoteRecipeForm, PromoteToolForm
from catalog.models import CatalogChange, Food
from core.i18n import normalize
from recipes.models import Recipe

LIST_URL = "admin:catalog_curation"
DONE_MESSAGE = _(
    "Done. Export the catalog files (Foods, Tools, Recipes) to keep the repository in step."
)


def _require_admin(request: HttpRequest) -> None:
    if not request.user.is_superuser:
        raise PermissionDenied


def _context(request: HttpRequest, title: str, **extra: Any) -> dict[str, Any]:
    return {**admin.site.each_context(request), "title": title, **extra}


def curation_list(request: HttpRequest) -> HttpResponse:
    """Custom foods, recipes and tools, with what each can become."""
    _require_admin(request)
    tab = request.GET.get("tab", "foods")
    context = _context(request, _("Curation"), tab=tab)
    if tab == "recipes":
        context["recipes"] = custom_recipes()
    elif tab == "tools":
        context["tools"] = custom_tool_names()
    elif tab == "history":
        context["changes"] = CatalogChange.objects.select_related("actor")[:100]
    else:
        context["tab"] = "foods"
        context["groups"] = custom_food_groups()
    return TemplateResponse(request, "admin/catalog/curation_list.html", context)


def _flow(
    request: HttpRequest,
    form: Any,
    *,
    title: str,
    preview: Callable[[dict[str, Any]], CurationPreview | None],
    apply: Callable[[dict[str, Any], CurationPreview | None], object],
    extra: dict[str, Any] | None = None,
) -> HttpResponse:
    """Form, then a preview with a Confirm button, then the change (and back to the list)."""
    shown: CurationPreview | None = None
    if request.method == "POST" and form.is_valid():
        try:
            shown = preview(form.cleaned_data)
            if "confirm" in request.POST:
                expected = CurationPreview.from_token(request.POST.get("expected", ""))
                if expected is None:
                    raise CurationError(_("Preview the change first."))
                apply(form.cleaned_data, expected)
                messages.success(request, DONE_MESSAGE)
                return HttpResponseRedirect(reverse(LIST_URL))
        except CurationError as error:
            form.add_error(None, str(error))
            shown = None
    context = _context(request, title, form=form, preview=shown, **(extra or {}))
    return TemplateResponse(request, "admin/catalog/curation_form.html", context)


def _food(pk: int) -> Food:
    return get_object_or_404(Food, pk=pk, household__isnull=False)


def promote_food(request: HttpRequest, pk: int) -> HttpResponse:
    _require_admin(request)
    food = _food(pk)
    initial = {
        "name_en": food.name_en,
        "measure_type": food.measure_type,
        "aisle": food.aisle,
    }
    form = PromoteFoodForm(request.POST or None, initial=initial)

    def numbers(data: dict[str, Any]) -> dict[str, Any]:
        return {"measure_type": data["measure_type"], "factor": data["factor"]}

    return _flow(
        request,
        form,
        title=_("Promote “%(name)s” to the catalog") % {"name": food.name_en},
        preview=lambda data: curation.preview_promote_food(food=food, **numbers(data)),
        apply=lambda data, expected: curation.promote_food(
            actor=request.user,
            food=food,
            key=data["key"],
            name_en=data["name_en"],
            name_fr=data["name_fr"],
            aisle=data["aisle"],
            expected=expected,
            **numbers(data),
        ),
        extra={"subject": food, "unit": food.unit},
    )


def merge_food(request: HttpRequest, pk: int) -> HttpResponse:
    _require_admin(request)
    food = _food(pk)
    form = MergeFoodForm(request.POST or None)
    same = [
        other
        for other in Food.objects.filter(household__isnull=False).exclude(pk=food.pk)
        if normalize(other.name_en) == normalize(food.name_en)
    ]
    form.fields["also"].queryset = (  # type: ignore[attr-defined]
        Food.objects.filter(pk__in=[other.pk for other in same])
    )

    def sources(data: dict[str, Any]) -> list[Food]:
        return [food, *data["also"]]

    def factors(data: dict[str, Any]) -> dict[int, Decimal] | None:
        """The conversion applies only to foods whose measure differs from the target's."""
        if data["factor"] is None:
            return None
        return {
            source.pk: data["factor"]
            for source in sources(data)
            if source.measure_type != data["target"].measure_type
        }

    return _flow(
        request,
        form,
        title=_("Merge “%(name)s” into a catalog food") % {"name": food.name_en},
        preview=lambda data: curation.preview_merge_foods(
            sources=sources(data), target=data["target"], factors=factors(data)
        ),
        apply=lambda data, expected: curation.merge_foods(
            actor=request.user,
            sources=sources(data),
            target=data["target"],
            factors=factors(data),
            expected=expected,
        ),
        extra={"subject": food, "unit": food.unit},
    )


def promote_recipe(request: HttpRequest, pk: int) -> HttpResponse:
    _require_admin(request)
    recipe = get_object_or_404(Recipe, pk=pk, household__isnull=False)
    form = PromoteRecipeForm(request.POST or None, initial={"name_en": recipe.name_en})
    return _flow(
        request,
        form,
        title=_("Promote “%(name)s” to the catalog") % {"name": recipe.name_en},
        preview=lambda data: CurationPreview(recipe_lines=recipe.ingredients.count(), households=1),
        apply=lambda data, expected: curation.promote_recipe(
            actor=request.user,
            recipe=recipe,
            key=data["key"],
            name_en=data["name_en"],
            name_fr=data["name_fr"],
        ),
        extra={"subject": recipe, "blockers": curation.recipe_blockers(recipe)},
    )


def promote_tool(request: HttpRequest) -> HttpResponse:
    _require_admin(request)
    name = request.GET.get("name") or request.POST.get("name", "")
    if not name:
        raise Http404
    form = PromoteToolForm(request.POST or None, initial={"name_en": name})
    return _flow(
        request,
        form,
        title=_("Promote the tool “%(name)s” to the catalog") % {"name": name},
        preview=lambda data: curation.preview_promote_tool(name=name),
        apply=lambda data, expected: curation.promote_tool(
            actor=request.user,
            name=name,
            key=data["key"],
            name_en=data["name_en"],
            name_fr=data["name_fr"],
            existing=data["existing"],
        ),
        extra={"subject": name, "hidden": {"name": name}},
    )
