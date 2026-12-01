"""Grocery pages: what to buy, and recording shopping."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views import View

from groceries import queries
from households.mixins import HouseholdMemberRequiredMixin


class GroceryPageView(HouseholdMemberRequiredMixin, View):
    """Shared helpers for the household's grocery pages."""

    active_tab = "groceries"

    def page(self, request: HttpRequest, template: str, **context: Any) -> HttpResponse:
        context.update(household=self.household, active_tab=self.active_tab)
        return render(request, template, context)

    def url(self, name: str, **kwargs: Any) -> str:
        return reverse(f"groceries:{name}", kwargs={"household_id": self.household.pk, **kwargs})


class GroceriesView(GroceryPageView):
    """The grocery list: a tab root."""

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self.page(
            request, "groceries/list.html", grocery=queries.grocery_list(self.household)
        )


class ShopView(GroceryPageView):
    """Recording shopping (filled in at the next step)."""

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return HttpResponse(status=501)
