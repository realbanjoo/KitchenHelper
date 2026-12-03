"""Grocery pages: what to buy, and recording shopping."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _

from core.errors import DomainError
from core.feedback import refuse
from groceries import forms, queries, services
from groceries.errors import StaleListError
from households.errors import PermissionDeniedError
from households.pages import HouseholdPageView


class GroceryPageView(HouseholdPageView):
    """Shared helpers for the household's grocery pages."""

    active_tab = "groceries"
    url_namespace = "groceries"


SESSION_GROUP = "grocery_group"


class GroceriesView(GroceryPageView):
    """The grocery checklist: tick what was bought, edit it on the spot, save once."""

    def group(self, request: HttpRequest) -> str:
        """The chosen grouping: from the link, else the last one used, else by aisle."""
        asked = request.GET.get("group", "")
        if asked in forms.GROUPS:
            request.session[SESSION_GROUP] = asked
            return asked
        saved = request.session.get(SESSION_GROUP, "")
        return str(saved) if saved in forms.GROUPS else forms.DEFAULT_GROUP

    def show(
        self, request: HttpRequest, grocery: queries.GroceryList, form: forms.ShoppingForm | None
    ) -> HttpResponse:
        group = self.group(request)
        return self.page(
            request,
            "groceries/list.html",
            grocery=grocery,
            form=form or forms.ShoppingForm(grocery=grocery, group=group),
            group=group,
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self.show(request, queries.grocery_list(self.household), None)

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        grocery = queries.grocery_list(self.household)
        if request.POST.get("lines") != grocery.signature:
            refuse(
                request,
                _("Your list changed while you were shopping. Check it again."),
                warning=True,
            )
            return redirect(request.get_full_path())
        form = forms.ShoppingForm(request.POST, grocery=grocery, group=self.group(request))
        if not form.is_valid():
            return self.show(request, grocery, form)
        try:
            result = services.record_shopping(
                actor=self.user, household=self.household, data=form.to_input()
            )
        except StaleListError as error:
            refuse(request, str(error), warning=True)
            return redirect(request.get_full_path())
        except PermissionDeniedError as error:
            raise Http404 from error
        except DomainError as error:
            form.add_error(None, str(error))  # shown once, inside the form
            return self.show(request, grocery, form)
        _report(request, result)
        return redirect(request.get_full_path())


class ShopView(GroceryPageView):
    """The old "record shopping" page: the list is the form now."""

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        target = self.url("list")
        group = request.GET.get("group", "")
        if group in forms.GROUPS:
            target = f"{target}?group={group}"
        return redirect(target, permanent=True)


def _report(request: HttpRequest, result: services.ShoppingResult) -> None:
    def join(lines: tuple[services.BoughtLine, ...]) -> str:
        return ", ".join(f"{line.label} {line.text}" for line in lines)

    parts = []
    if result.ingredients:
        parts.append(_("Added to your stock: %(items)s.") % {"items": join(result.ingredients)})
    if result.tools:
        names = ", ".join(line.label for line in result.tools)
        parts.append(_("Tools you own now: %(items)s.") % {"items": names})
    messages.success(request, " ".join(parts))
