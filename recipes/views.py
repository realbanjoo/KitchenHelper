"""Recipe pages: the list, one recipe with scaled amounts, copy and delete."""

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from core.errors import DomainError
from households.errors import PermissionDeniedError
from households.mixins import HouseholdMemberRequiredMixin
from recipes import queries, services
from recipes.errors import RecipeNotFoundError
from recipes.models import Recipe
from recipes.scaling import MAX_SERVINGS

MAX_SEARCH_LENGTH = 100


class RecipePageView(HouseholdMemberRequiredMixin, View):
    """Shared helpers for the household's recipe pages."""

    active_tab = "recipes"

    def page(self, request: HttpRequest, template: str, **context: Any) -> HttpResponse:
        context.update(household=self.household, active_tab=self.active_tab)
        return render(request, template, context)

    def url(self, name: str, **kwargs: Any) -> str:
        return reverse(f"recipes:{name}", kwargs={"household_id": self.household.pk, **kwargs})

    def fail(self, request: HttpRequest, error: DomainError) -> None:
        if isinstance(error, PermissionDeniedError):
            raise Http404 from error
        messages.error(request, str(error))

    def visible_recipe(self, recipe_id: int) -> Recipe:
        """A catalog recipe or one of this household's own; anything else is a 404."""
        try:
            return queries.visible_recipe(self.household, recipe_id)
        except RecipeNotFoundError:
            raise Http404("No recipe found") from None

    def own_recipe(self, recipe_id: int) -> Recipe:
        return get_object_or_404(Recipe, pk=recipe_id, household=self.household)


class RecipeListView(RecipePageView):
    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        scope = request.GET.get("scope", "all")
        if scope not in queries.SCOPES:
            scope = "all"
        query = request.GET.get("q", "").strip()[:MAX_SEARCH_LENGTH]
        rows = queries.recipes_for_household(self.household, scope=scope, query=query)
        scopes = [("all", _("All")), ("mine", _("Mine")), ("catalog", _("Catalog"))]
        return self.page(
            request, "recipes/list.html", rows=rows, scope=scope, q=query, scopes=scopes
        )


class RecipeDetailView(RecipePageView):
    def get(self, request: HttpRequest, household_id: Any, recipe_id: int) -> HttpResponse:
        try:
            detail = queries.recipe_detail(self.household, recipe_id, request.GET.get("servings"))
        except RecipeNotFoundError:
            raise Http404("No recipe found") from None
        return self.page(
            request,
            "recipes/detail.html",
            detail=detail,
            fewer=max(1, detail.servings - 1),
            more=min(MAX_SERVINGS, detail.servings + 1),
        )


class RecipeCopyView(RecipePageView):
    http_method_names = ["post"]

    def post(self, request: HttpRequest, household_id: Any, recipe_id: int) -> HttpResponse:
        source = self.visible_recipe(recipe_id)
        try:
            copy = services.copy_to_household(
                actor=self.user, household=self.household, recipe=source
            )
        except DomainError as error:
            self.fail(request, error)
            return redirect(self.url("detail", recipe_id=source.pk))
        messages.success(request, _("Copied to your recipes. You can change it now."))
        return redirect(self.url("detail", recipe_id=copy.pk))


class RecipeDeleteView(RecipePageView):
    """Asks first (GET), deletes on POST. Only the household's own recipes."""

    def get(self, request: HttpRequest, household_id: Any, recipe_id: int) -> HttpResponse:
        recipe = self.own_recipe(recipe_id)
        return render(
            request,
            "households/confirm.html",
            {
                "heading": _("Delete %(name)s?") % {"name": recipe.display_name},
                "message": _("The recipe and its steps are removed for good."),
                "confirm_label": _("Yes, delete"),
                "action_url": request.path,
                "back_url": self.url("detail", recipe_id=recipe.pk),
            },
        )

    def post(self, request: HttpRequest, household_id: Any, recipe_id: int) -> HttpResponse:
        recipe = self.own_recipe(recipe_id)
        try:
            services.delete_recipe(actor=self.user, household=self.household, recipe=recipe)
        except DomainError as error:
            self.fail(request, error)
            return redirect(self.url("detail", recipe_id=recipe.pk))
        messages.success(request, _("Recipe deleted."))
        return redirect(self.url("list"))
