"""Plan pages: the list, adding, changing and removing planned items."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import format_html
from django.utils.translation import gettext as _

from core.errors import DomainError
from core.feedback import refuse
from households.errors import PermissionDeniedError
from households.pages import HouseholdPageView
from plans import forms, queries, services
from plans.errors import AlreadyDoneError
from plans.models import Kind, PlanEntry, Status
from plans.plan_filter import PlanFilter, facet_counts, filter_items, group_items, panel_facets
from recipes import queries as recipe_queries
from recipes.errors import RecipeNotFoundError
from recipes.scaling import clamp_servings
from suggestions import queries as suggestions

KIND_CHOICES = (
    (Kind.COOK, _("Cook a recipe")),
    (Kind.PREP, _("Meal prep session")),
)


class PlanPageView(HouseholdPageView):
    """Shared helpers for the household's plan pages."""

    active_tab = "plan"
    url_namespace = "plans"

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
    """The plan as a table with a filter panel.

    Filters, grouping, sort and density are plain GET parameters (see ``PlanFilter``), so the
    page works without JavaScript.
    """

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        plan = queries.plan_view(self.household)
        panel = PlanFilter.from_params(request.GET)
        items = filter_items(plan.planned, panel)
        counts = facet_counts(list(plan.planned), panel)
        return self.page(
            request,
            "plans/plan.html",
            plan=plan,
            panel=panel,
            facets=panel_facets(panel, counts),
            grouped=group_items(items, panel),
            counts=counts,
            group_choices=[("kind", _("Kind")), ("status", _("Status")), ("none", _("None"))],
            sort_choices=[("added", _("Order added")), ("name", _("Name"))],
            use_soon=suggestions.use_soon(self.household),
            show_all_url=request.path,
        )


class EntryFormView(PlanPageView):
    """Shared by add and edit: the form for one kind of item."""

    heading = ""
    submit_label = ""
    creates = False  # True when saving makes a new item (the page must not lock while it waits)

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
        return self.page(
            request,
            "plans/entry_form.html",
            heading=self.heading_for(form.kind),
            form=form,
            kind=self.kind(),
            error=error,
            recipe_names=names if form.kind in forms.RECIPE_KINDS else [],
            submit_label=self.submit_label,
            back_url=self.url("plan"),
            back_label=_("Plan"),
            offline_label=self.heading_for(form.kind),
            offline_next=self.url("plan"),
            creates=self.creates,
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
    creates = True

    def kind(self) -> str:
        # A change sent from the phone's queue arrives without the query: the kind is in the body.
        chosen = self.request.GET.get("kind", "") or self.request.POST.get("kind", "")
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
            refuse(request, _("Choose what to plan first."))  # a replay sees this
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
            "core/confirm.html",
            {
                "heading": _("Remove %(name)s from the plan?") % {"name": entry.title},
                "message": (
                    _(
                        "Nothing changes in your stock. The groceries list will no longer "
                        "include what this needs."
                    )
                    if entry.recipe_id
                    else _("Nothing changes in your stock.")
                ),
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
            messages.success(request, self.removed_message(entry))
        return redirect(self.url("plan"))

    def removed_message(self, entry: PlanEntry) -> str:
        """ "Removed", with a way back for a planned recipe (the form is filled in again)."""
        if not entry.recipe_id:
            return _("Removed from the plan.")
        again = f"{self.url('add')}?kind=cook&recipe={entry.recipe_id}&servings={entry.servings}"
        return format_html(
            '{} <a href="{}">{}</a>', _("Removed from the plan."), again, _("Add it back")
        )
