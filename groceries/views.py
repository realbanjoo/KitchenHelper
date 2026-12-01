"""Grocery pages: what to buy, and recording shopping."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from core.errors import DomainError
from groceries import forms, queries, services
from groceries.errors import StaleListError
from households.errors import PermissionDeniedError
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
    """Record shopping: the list pre-filled for the user to validate or edit."""

    def show(self, request: HttpRequest, form: forms.ShoppingForm) -> HttpResponse:
        return self.page(
            request,
            "groceries/shop.html",
            form=form,
            back_url=self.url("list"),
            back_label=_("Groceries"),
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        grocery = queries.grocery_list(self.household)
        if grocery.is_empty:
            messages.info(request, _("There is nothing to record: your list is empty."))
            return redirect(self.url("list"))
        return self.show(request, forms.ShoppingForm(grocery=grocery))

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        grocery = queries.grocery_list(self.household)
        if request.POST.get("lines") != grocery.signature:
            messages.warning(
                request, _("Your list changed while you were shopping. Check it again.")
            )
            return redirect(self.url("shop"))
        form = forms.ShoppingForm(request.POST, grocery=grocery)
        if not form.is_valid():
            return self.show(request, form)
        try:
            result = services.record_shopping(
                actor=self.user, household=self.household, data=form.to_input()
            )
        except StaleListError as error:
            messages.warning(request, str(error))
            return redirect(self.url("shop"))
        except PermissionDeniedError as error:
            raise Http404 from error
        except DomainError as error:
            form.add_error(None, str(error))  # shown once, inside the form
            return self.show(request, form)
        self.report(request, result)
        return redirect(self.url("list"))

    @staticmethod
    def report(request: HttpRequest, result: services.ShoppingResult) -> None:
        def join(lines: tuple[services.BoughtLine, ...]) -> str:
            return ", ".join(f"{line.label} {line.text}" for line in lines)

        parts = []
        if result.ingredients:
            parts.append(_("Added to your stock: %(items)s.") % {"items": join(result.ingredients)})
        if result.meals:
            parts.append(_("Ready meals in your stock: %(items)s.") % {"items": join(result.meals)})
        if result.tools:
            names = ", ".join(line.label for line in result.tools)
            parts.append(_("Tools you own now: %(items)s.") % {"items": names})
        messages.success(request, " ".join(parts))
