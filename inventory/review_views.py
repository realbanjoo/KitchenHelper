"""The "Did you mean ...?" page: members match foods they added with the shared catalog."""

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _

from catalog import matching
from catalog.models import Food
from core.errors import DomainError
from curation import services as curation
from inventory.forms import MatchAnswerForm
from inventory.views import StockPageView


class FoodReviewView(StockPageView):
    """Own foods that may be catalog foods. Nothing is merged without a member's answer."""

    def _page(self, request: HttpRequest) -> HttpResponse:
        asked = matching.suggestions(self.household)
        return self.page(
            request,
            "inventory/food_review.html",
            suggestions=asked,
            exact_count=sum(1 for s in asked if s.all_exact),
            back_url=self.stock_url,
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self._page(request)

    def _own(self, food_id: int) -> Food:
        return get_object_or_404(Food, pk=food_id, household=self.household)

    def _accept(self, request: HttpRequest, form: MatchAnswerForm) -> None:
        source = self._own(form.cleaned_data["food"])
        target = get_object_or_404(Food, pk=form.cleaned_data["target"], household__isnull=True)
        curation.merge_own_food(
            actor=self.user,
            household=self.household,
            source=source,
            target=target,
            factor=form.cleaned_data["factor"],
        )
        messages.success(
            request, _("%(name)s is now %(target)s.") % {"name": source, "target": target}
        )

    def _accept_exact(self, request: HttpRequest) -> None:
        merged = 0
        for suggestion in matching.suggestions(self.household):
            if not suggestion.all_exact:
                continue
            try:  # one that changed meanwhile must not stop the others
                curation.merge_own_food(
                    actor=self.user,
                    household=self.household,
                    source=suggestion.food,
                    target=suggestion.candidates[0].food,
                )
            except DomainError:
                continue
            merged += 1
        messages.success(request, _("%(n)d foods matched with the catalog.") % {"n": merged})

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        action = request.POST.get("action", "")
        form = MatchAnswerForm(request.POST)
        try:
            if action == "accept_exact":
                self._accept_exact(request)
            elif action in ("accept", "dismiss") and form.is_valid():
                if action == "dismiss":
                    matching.dismiss(
                        household=self.household, food=self._own(form.cleaned_data["food"])
                    )
                else:
                    self._accept(request, form)
            else:
                raise Http404("Unknown answer")
        except DomainError as error:
            self.fail(request, error)
        return redirect(request.path)
