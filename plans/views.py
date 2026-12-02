"""Plan pages: the list, adding, changing and removing items, finishing an item to buy."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from catalog.measures import MeasureType
from catalog.models import Food, visible_foods
from core.errors import DomainError
from households.errors import PermissionDeniedError
from households.mixins import HouseholdMemberRequiredMixin
from plans import forms, queries, services
from plans.errors import AlreadyDoneError
from plans.models import Kind, PlanEntry, Status
from recipes import queries as recipe_queries
from recipes.errors import RecipeNotFoundError
from recipes.scaling import clamp_servings
from suggestions import queries as suggestions

KIND_CHOICES = (
    (Kind.COOK, _("Cook a recipe")),
    (Kind.PREP, _("Meal prep session")),
    (Kind.STOCK, _("Eat a prepared dish from stock")),
    (Kind.BUY, _("Buy a food")),
)


class PlanPageView(HouseholdMemberRequiredMixin, View):
    """Shared helpers for the household's plan pages."""

    active_tab = "plan"

    def page(self, request: HttpRequest, template: str, **context: Any) -> HttpResponse:
        context.update(household=self.household, active_tab=self.active_tab)
        return render(request, template, context)

    def url(self, name: str, **kwargs: Any) -> str:
        return reverse(f"plans:{name}", kwargs={"household_id": self.household.pk, **kwargs})

    def fail(self, request: HttpRequest, error: DomainError) -> None:
        if isinstance(error, PermissionDeniedError):
            raise Http404 from error
        messages.error(request, str(error))

    def entry(self, entry_id: int) -> PlanEntry:
        return get_object_or_404(PlanEntry, pk=entry_id, household=self.household)

    def planned_entry(self, entry_id: int) -> PlanEntry:
        found = self.entry(entry_id)
        if found.status == Status.DONE:
            raise Http404("Already done")
        return found

    def open_entry(self, entry_id: int) -> PlanEntry:
        """A planned entry; a done one is a friendly message (a double tap), not a 404."""
        found = self.entry(entry_id)
        if found.status == Status.DONE:
            raise AlreadyDoneError(_("This item is already done."))
        return found


class PlanView(PlanPageView):
    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self.page(
            request,
            "plans/plan.html",
            plan=queries.plan_view(self.household),
            use_soon=suggestions.use_soon(self.household),
            show_all_url=request.path,
        )


class EntryFormView(PlanPageView):
    """Shared by add and edit: the form for one kind of item."""

    heading = ""
    submit_label = ""

    def kind(self) -> str:
        raise NotImplementedError

    def heading_for(self, kind: str) -> str:
        """The page title: the kind of item being planned, so it is clear what was chosen."""
        labels = {str(value): str(label) for value, label in KIND_CHOICES}
        return labels.get(kind, str(self.heading))

    def current(self) -> PlanEntry | None:
        return None

    def save(self, data: services.EntryInput) -> None:
        raise NotImplementedError

    def render_form(
        self, request: HttpRequest, form: forms.EntryForm, error: str = ""
    ) -> HttpResponse:
        names = [row.label for row in recipe_queries.recipes_for_household(self.household)]
        foods = sorted(
            {
                food.display_name
                for food in Food.objects.filter(visible_foods(self.household)).exclude(
                    measure_type=MeasureType.LEVEL
                )
                if not food.always_available
            }
        )
        return self.page(
            request,
            "plans/entry_form.html",
            heading=self.heading_for(form.kind),
            form=form,
            kind=self.kind(),
            error=error,
            recipe_names=names if form.kind in forms.RECIPE_KINDS else [],
            food_names=foods if form.kind == Kind.BUY else [],
            submit_label=self.submit_label,
            back_url=self.url("plan"),
            back_label=_("Plan"),
        )

    def build(self, data: Any = None, initial: dict[str, Any] | None = None) -> forms.EntryForm:
        return forms.EntryForm(data, initial=initial, kind=self.kind(), household=self.household)

    def post(self, request: HttpRequest, household_id: Any, **kwargs: Any) -> HttpResponse:
        self.current()
        form = self.build(request.POST)
        if not form.is_valid():
            return self.render_form(request, form)
        try:
            self.save(form.to_input())
        except DomainError as error:
            if isinstance(error, PermissionDeniedError):
                raise Http404 from error
            return self.render_form(request, form, str(error))
        messages.success(request, _("Saved to your plan."))
        return redirect(self.url("plan"))


class AddView(EntryFormView):
    heading = _("Add to the plan")
    submit_label = _("Add to the plan")

    def kind(self) -> str:
        chosen = self.request.GET.get("kind", "")
        if chosen not in Kind.values:
            raise ValueError("no kind chosen")
        return chosen

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        try:
            kind = self.kind()
        except ValueError:
            return self.page(
                request,
                "plans/add_kind.html",
                kinds=KIND_CHOICES,
                back_url=self.url("plan"),
                back_label=_("Plan"),
            )
        initial: dict[str, Any] = {}
        recipe_id = request.GET.get("recipe", "")
        if kind in forms.RECIPE_KINDS and recipe_id.isascii() and recipe_id.isdigit():
            try:
                recipe = recipe_queries.visible_recipe(self.household, int(recipe_id))
                portions = clamp_servings(request.GET.get("servings"), default=recipe.servings)
                initial = {"recipe_name": recipe.display_name, "servings": portions}
            except RecipeNotFoundError:
                pass
        return self.render_form(request, self.build(initial=initial))

    def post(self, request: HttpRequest, household_id: Any, **kwargs: Any) -> HttpResponse:
        try:
            self.kind()
        except ValueError:
            return redirect(self.url("add"))
        return super().post(request, household_id, **kwargs)

    def save(self, data: services.EntryInput) -> None:
        services.create_entry(actor=self.user, household=self.household, data=data)


class EditView(EntryFormView):
    heading = _("Change this item")
    submit_label = _("Save")

    def current(self) -> PlanEntry:
        return self.planned_entry(self.kwargs["entry_id"])

    def kind(self) -> str:
        return self.current().kind

    def get(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        entry = self.current()
        return self.render_form(request, self.build(initial=forms.initial_for(entry)))

    def save(self, data: services.EntryInput) -> None:
        services.update_entry(
            actor=self.user, household=self.household, entry=self.current(), data=data
        )


class DeleteView(PlanPageView):
    def get(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        entry = self.entry(entry_id)
        return render(
            request,
            "households/confirm.html",
            {
                "heading": _("Remove %(name)s from the plan?") % {"name": entry.title},
                "message": _("Nothing changes in your stock."),
                "confirm_label": _("Yes, remove"),
                "action_url": request.path,
                "back_url": self.url("plan"),
                "back_label": _("Plan"),
                "offline_queue": True,  # a quick action: it can be saved without signal
            },
        )

    def post(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        entry = self.entry(entry_id)
        try:
            services.delete_entry(actor=self.user, household=self.household, entry=entry)
        except DomainError as error:
            self.fail(request, error)
        else:
            messages.success(request, _("Removed from the plan."))
        return redirect(self.url("plan"))


class DoneView(PlanPageView):
    """Finish an item to buy. POST only."""

    http_method_names = ["post"]

    def post(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        entry = self.entry(entry_id)
        try:
            services.mark_done(actor=self.user, household=self.household, entry=entry)
        except DomainError as error:
            self.fail(request, error)
        else:
            messages.success(request, _("Done."))
        return redirect(self.url("plan"))
