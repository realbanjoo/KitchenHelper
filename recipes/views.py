"""Recipe pages: the list, one recipe with scaled amounts, copy and delete."""

from typing import Any
from urllib.parse import quote

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from core.errors import DomainError
from households.errors import PermissionDeniedError
from households.mixins import HouseholdMemberRequiredMixin
from recipes import forms, queries, services
from recipes.errors import RecipeNotFoundError, UnknownFoodError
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
            at_min=detail.servings <= 1,
            at_max=detail.servings >= MAX_SERVINGS,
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
        return redirect(self.url("edit", recipe_id=copy.pk))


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
                "back_label": recipe.display_name,
                "offline_queue": True,  # it can be saved without signal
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


MORE_ROWS = {"ingredients": 6, "steps": 3, "tools": 2}


class RecipeFormView(RecipePageView):
    """Shared by create and edit: show the four forms, validate them, hand them to services."""

    heading = ""

    def recipe(self) -> Recipe | None:
        return None

    def back_url(self) -> str:
        return self.url("list")

    def back_label(self) -> str:
        return str(_("Recipes"))

    def save(self, data: Any) -> Recipe:
        raise NotImplementedError

    def render_forms(
        self,
        request: HttpRequest,
        parts: tuple[Any, Any, Any, Any],
        error: str = "",
        unknown: bool = False,
    ) -> HttpResponse:
        header, ingredients, steps, tools = parts
        suggestions = forms.suggestions_for(self.household)
        custom = reverse("inventory:food_new", kwargs={"household_id": self.household.pk})
        return self.page(
            request,
            "recipes/form.html",
            heading=self.heading,
            header=header,
            ingredients=ingredients,
            steps=steps,
            tools=tools,
            suggestions=suggestions,
            error=error,
            custom_url=f"{custom}?next={quote(request.path)}" if unknown else "",
            back_url=self.back_url(),
            back_label=self.back_label(),
            back_to_list=self.url("list"),
            creates=self.recipe() is None,
        )

    def post(self, request: HttpRequest, household_id: Any, **kwargs: Any) -> HttpResponse:
        self.recipe()  # a 404 before reading anything
        parts = (
            forms.RecipeForm(request.POST),
            forms.ingredient_formset(request.POST),
            forms.step_formset(request.POST),
            forms.tool_formset(request.POST),
        )
        if not all(part.is_valid() for part in parts):
            return self.render_forms(request, parts)
        try:
            saved = self.save(forms.recipe_input(*parts))
        except DomainError as error:
            if isinstance(error, PermissionDeniedError):
                raise Http404 from error
            return self.render_forms(
                request, parts, str(error), unknown=isinstance(error, UnknownFoodError)
            )
        messages.success(request, _("Recipe saved."))
        if "more" in request.POST:
            return redirect(f"{self.url('edit', recipe_id=saved.pk)}?more=1")
        return redirect(self.url("detail", recipe_id=saved.pk))


class RecipeCreateView(RecipeFormView):
    heading = _("New recipe")

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        parts = (
            forms.RecipeForm(),
            forms.ingredient_formset(),
            forms.step_formset(),
            forms.tool_formset(),
        )
        return self.render_forms(request, parts)

    def save(self, data: Any) -> Recipe:
        return services.create_recipe(actor=self.user, household=self.household, data=data)


class RecipeEditView(RecipeFormView):
    heading = _("Edit recipe")

    def recipe(self) -> Recipe:
        return self.own_recipe(self.kwargs["recipe_id"])

    def back_url(self) -> str:
        return self.url("detail", recipe_id=self.recipe().pk)

    def back_label(self) -> str:
        return self.recipe().display_name

    def get(self, request: HttpRequest, household_id: Any, recipe_id: int) -> HttpResponse:
        recipe = self.recipe()
        header, ingredients, steps, tools = forms.forms_for(recipe)
        if request.GET.get("more"):
            ingredients = forms.ingredient_formset(
                initial=ingredients.initial, extra=MORE_ROWS["ingredients"]
            )
            steps = forms.step_formset(initial=steps.initial, extra=MORE_ROWS["steps"])
            tools = forms.tool_formset(initial=tools.initial, extra=MORE_ROWS["tools"])
        return self.render_forms(request, (header, ingredients, steps, tools))

    def save(self, data: Any) -> Recipe:
        return services.update_recipe(
            actor=self.user, household=self.household, recipe=self.recipe(), data=data
        )
