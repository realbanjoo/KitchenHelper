"""Pages for cooking an item and for eating a prepared dish."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _

from core.errors import DomainError
from inventory.defaults import format_portions
from inventory.queries import stock_for_household
from plans import cook_forms, cooking, services
from plans.errors import AlreadyDoneError
from plans.models import Kind
from plans.views import PlanPageView
from recipes.scaling import clamp_servings


def _lines(items: tuple[cooking.ResultLine, ...]) -> str:
    return ", ".join(f"{item.label} {item.text}" for item in items)


class CookView(PlanPageView):
    """The pre-filled confirmation: nothing changes until the cook saves it."""

    def stock_choices(self) -> list[tuple[str, str]]:
        return [
            (str(row.item.pk), f"{row.label} ({row.quantity_text})")
            for row in stock_for_household(self.household)
        ]

    def build(self, entry_id: int, servings: str | None, data: Any = None) -> cook_forms.CookForm:
        entry = self.planned_entry(entry_id)
        wanted = clamp_servings(servings, default=entry.servings)
        suggestion = cooking.cook_suggestion(self.household, entry, wanted)
        return cook_forms.CookForm(data, suggestion=suggestion, stock_choices=self.stock_choices())

    def show(
        self, request: HttpRequest, form: cook_forms.CookForm, error: str = ""
    ) -> HttpResponse:
        return self.page(
            request,
            "plans/cook.html",
            form=form,
            suggestion=form.suggestion,
            error=error,
            back_url=self.url("plan"),
            back_label=_("Plan"),
        )

    def get(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        try:
            form = self.build(entry_id, request.GET.get("servings"))
        except DomainError as error:
            self.fail(request, error)
            return redirect(self.url("plan"))
        return self.show(request, form)

    def post(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        try:
            form = self.build(entry_id, request.POST.get("servings_cooked"), request.POST)
        except DomainError as error:
            self.fail(request, error)
            return redirect(self.url("plan"))
        if not form.is_valid():
            return self.show(request, form)
        try:
            result = cooking.cook_entry(
                actor=self.user,
                household=self.household,
                entry=form.suggestion.entry,
                data=form.to_input(),
            )
        except AlreadyDoneError as error:
            self.fail(request, error)
            return redirect(self.url("plan"))
        except DomainError as error:
            self.fail(request, error)
            return self.show(request, form, str(error))
        self.report(request, form.suggestion.entry.title, result)
        return redirect(self.url("plan"))

    @staticmethod
    def report(request: HttpRequest, title: str, result: cooking.CookResult) -> None:
        parts = [_("Cooked %(name)s.") % {"name": title}]
        if result.taken:
            parts.append(_("Taken from stock: %(items)s.") % {"items": _lines(result.taken)})
        if result.extras:
            parts.append(_("Also used: %(items)s.") % {"items": _lines(result.extras)})
        if result.stored:
            parts.append(_("Stored: %(items)s.") % {"items": _lines(result.stored)})
        messages.success(request, " ".join(parts))
        if result.missing:
            messages.warning(
                request, _("Not in stock: %(items)s.") % {"items": _lines(result.missing)}
            )


class EatView(PlanPageView):
    """Eat portions of a prepared dish that is in stock."""

    def entry_or_none(self, request: HttpRequest, entry_id: int) -> Any:
        entry = self.planned_entry(entry_id)
        if entry.kind != Kind.STOCK or entry.stock_item is None:
            messages.error(request, _("That dish is no longer in your stock."))
            return None
        return entry

    def show(self, request: HttpRequest, entry: Any, form: cook_forms.EatForm) -> HttpResponse:
        line = entry.stock_item
        return self.page(
            request,
            "plans/eat.html",
            entry=entry,
            form=form,
            in_stock=format_portions(line.amount or Decimal(0)),
            back_url=self.url("plan"),
            back_label=_("Plan"),
        )

    def get(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        entry = self.entry_or_none(request, entry_id)
        if entry is None:
            return redirect(self.url("plan"))
        return self.show(request, entry, cook_forms.EatForm(initial={"portions": entry.servings}))

    def post(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        entry = self.entry_or_none(request, entry_id)
        if entry is None:
            return redirect(self.url("plan"))
        form = cook_forms.EatForm(request.POST)
        if not form.is_valid():
            return self.show(request, entry, form)
        try:
            result = services.eat_from_stock(
                actor=self.user,
                household=self.household,
                entry=entry,
                portions=form.cleaned_data["portions"],
            )
        except DomainError as error:
            self.fail(request, error)
            return redirect(self.url("plan"))
        messages.success(
            request,
            _("Eaten: %(name)s, %(portions)s.")
            % {"name": entry.title, "portions": format_portions(result.eaten)},
        )
        if result.missing > 0:
            messages.warning(
                request,
                _("Not in stock: %(name)s %(portions)s.")
                % {"name": entry.title, "portions": format_portions(result.missing)},
            )
        return redirect(self.url("plan"))
