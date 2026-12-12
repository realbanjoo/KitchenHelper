"""Grocery pages: what to buy, and recording shopping."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _

from catalog.icons import icon_for_name
from core.errors import DomainError
from core.feedback import refuse
from groceries import forms, manual, queries, services
from groceries.errors import StaleListError
from groceries.grocery_filter import GroceryFilter, panel_facets
from groceries.models import ManualGroceryItem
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

    def manual_items(self) -> list[ManualGroceryItem]:
        """The household's own items, each with the icon of the food its name means."""
        items = list(ManualGroceryItem.objects.filter(household=self.household))
        for item in items:
            item.icon = icon_for_name(self.household, item.name)  # type: ignore[attr-defined]
        return items

    def show(
        self,
        request: HttpRequest,
        grocery: queries.GroceryList,
        form: forms.ShoppingForm | None,
        manual_form: forms.ManualItemForm | None = None,
    ) -> HttpResponse:
        group = self.group(request)
        panel = GroceryFilter.from_params(request.GET, group=group)
        form = form or forms.ShoppingForm(grocery=grocery, group=group, panel=panel)
        return self.page(
            request,
            "groceries/list.html",
            grocery=grocery,
            form=form,
            panel=panel,
            counts=form.counts,
            facets=panel_facets(panel, form.counts),
            group_choices=[("aisle", _("Aisle")), ("recipe", _("Recipe"))],
            panel_action=request.path,
            group=group,
            manual_items=self.manual_items(),
            manual_form=manual_form or forms.ManualItemForm(),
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
        panel = GroceryFilter.from_params(request.GET, group=self.group(request))
        form = forms.ShoppingForm(request.POST, grocery=grocery, group=panel.group, panel=panel)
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


class ManualAddView(GroceriesView):
    """Add an item typed in by hand. A refusal re-shows the list with the form's errors."""

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return redirect(self.url("list"))

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        form = forms.ManualItemForm(request.POST)
        if form.is_valid():
            try:
                manual.add_item(actor=self.user, household=self.household, **form.cleaned_data)
            except PermissionDeniedError as error:
                raise Http404 from error
            except DomainError as error:
                form.add_error(None, str(error))
            else:
                return redirect(f"{self.url('list')}#own-items")
        return self.show(request, queries.grocery_list(self.household), None, form)


class ManualItemView(GroceryPageView):
    """Base of the POST-only actions on one hand-written item."""

    def get(self, request: HttpRequest, household_id: Any, pk: int = 0) -> HttpResponse:
        return redirect(self.url("list"))

    def apply(self, request: HttpRequest, pk: int) -> None:
        raise NotImplementedError

    def post(self, request: HttpRequest, household_id: Any, pk: int = 0) -> HttpResponse:
        try:
            self.apply(request, pk)
        except (PermissionDeniedError, ManualGroceryItem.DoesNotExist) as error:
            raise Http404 from error
        return redirect(f"{self.url('list')}#own-items")


class ManualToggleView(ManualItemView):
    def apply(self, request: HttpRequest, pk: int) -> None:
        manual.set_done(
            actor=self.user,
            household=self.household,
            item_id=pk,
            done=request.POST.get("done") == "1",
        )


class ManualRemoveView(ManualItemView):
    def apply(self, request: HttpRequest, pk: int) -> None:
        manual.remove_item(actor=self.user, household=self.household, item_id=pk)


class ManualClearView(ManualItemView):
    def apply(self, request: HttpRequest, pk: int) -> None:
        manual.clear_done(actor=self.user, household=self.household)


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
