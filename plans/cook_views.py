"""Pages for cooking a planned item."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.utils.formats import localize_input
from django.utils.translation import gettext as _

from core.errors import DomainError
from core.feedback import refuse
from households.errors import PermissionDeniedError
from inventory.defaults import plain_decimal
from inventory.queries import stock_for_household
from plans import cook_forms, cooking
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

    def suggestion_for(self, entry_id: int, raw_servings: str | None) -> cooking.Suggestion:
        entry = self.open_entry(entry_id)
        servings = clamp_servings(raw_servings, default=entry.servings)
        return cooking.cook_suggestion(self.household, entry, servings)

    def show(self, request: HttpRequest, form: cook_forms.CookForm) -> HttpResponse:
        return self.page(
            request,
            "plans/cook.html",
            form=form,
            suggestion=form.suggestion,
            back_url=self.url("plan"),
            back_label=_("Plan"),
        )

    def back_to_plan(self, request: HttpRequest, error: DomainError) -> HttpResponse:
        self.fail(request, error)
        return redirect(self.url("plan"))

    def get(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        try:
            suggestion = self.suggestion_for(entry_id, request.GET.get("servings"))
        except DomainError as error:
            return self.back_to_plan(request, error)
        form = cook_forms.CookForm(suggestion=suggestion, stock_choices=self.stock_choices())
        return self.show(request, form)

    def post(self, request: HttpRequest, household_id: Any, entry_id: int) -> HttpResponse:
        try:
            suggestion = self.suggestion_for(entry_id, request.POST.get("servings_cooked"))
        except DomainError as error:
            return self.back_to_plan(request, error)
        servings = suggestion.servings
        if request.POST.get("lines") != cook_forms.signature_of(suggestion):
            refuse(
                request,
                _("This recipe changed while you had the form open. Check the amounts again."),
                warning=True,
            )
            return redirect(f"{self.url('cook', entry_id=entry_id)}?servings={servings}")
        posted_for = request.POST.get("suggested_for", "")
        if "update" in request.POST or (posted_for and posted_for != str(servings)):
            return self.recalculated(request, suggestion, posted_for)
        form = cook_forms.CookForm(
            request.POST, suggestion=suggestion, stock_choices=self.stock_choices()
        )
        if not form.is_valid():
            return self.show(request, form)
        try:
            result = cooking.cook_entry(
                actor=self.user,
                household=self.household,
                entry=suggestion.entry,
                data=form.to_input(),
            )
        except AlreadyDoneError as error:
            return self.back_to_plan(request, error)
        except PermissionDeniedError as error:
            raise Http404 from error
        except DomainError as error:
            form.add_error(None, str(error))  # shown once, inside the form
            return self.show(request, form)
        self.report(request, suggestion.entry.title, result)
        return redirect(self.url("plan"))

    def recalculated(
        self, request: HttpRequest, suggestion: cooking.Suggestion, posted_for: str
    ) -> HttpResponse:
        """New portions: recalculate the amounts and keep everything else the cook typed."""
        data = request.POST.copy()
        for line in suggestion.lines:
            if line.amount is not None:
                data[f"amount_{line.line_id}"] = localize_input(plain_decimal(line.amount))
        if suggestion.entry.kind == Kind.PREP and self._untouched_output(
            data, suggestion, posted_for
        ):
            data["stored_amount_0"] = localize_input(plain_decimal(suggestion.output.made))
        data["servings_cooked"] = data["suggested_for"] = str(suggestion.servings)
        data["lines"] = cook_forms.signature_of(suggestion)
        messages.info(
            request,
            _("Amounts updated for %(n)d portions. Check them, then mark as cooked.")
            % {"n": suggestion.servings},
        )
        form = cook_forms.CookForm(data, suggestion=suggestion, stock_choices=self.stock_choices())
        return self.show(request, form)

    @staticmethod
    def _untouched_output(data: Any, suggestion: cooking.Suggestion, posted_for: str) -> bool:
        """True when the first output row still holds what was pre-filled for the old portions."""
        if not posted_for.isdigit():
            return False
        before = cooking.default_output(suggestion.recipe, Kind.PREP, int(posted_for)).made
        return str(data.get("stored_amount_0", "")) == localize_input(plain_decimal(before))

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
