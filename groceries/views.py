"""Grocery pages: what to buy, and recording shopping."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views import View

from households.mixins import HouseholdMemberRequiredMixin


class GroceriesView(HouseholdMemberRequiredMixin, View):
    """The grocery list: a tab root."""

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        context = {"household": self.household, "active_tab": "groceries"}
        return render(request, "groceries/list.html", context)
