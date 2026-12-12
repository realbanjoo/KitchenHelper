"""Stock pages: the list, adding, editing, using, moving and discarding."""

from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.translation import gettext as _

from catalog import matching
from catalog.measures import LOCATION_LABELS, MeasureType, StorageLocation
from core.errors import DomainError
from inventory import queries, removal, services
from inventory.defaults import (
    plain_decimal,
)
from inventory.forms import DiscardForm, MoveForm, StockEntryForm, UseForm
from inventory.models import DiscardReason, StockItem
from inventory.pages import StockPageView
from inventory.stock_filter import StockFilter, facet_counts, filter_stock, group_rows
from suggestions import queries as suggestions

# --- The list --------------------------------------------------------------------------------


class StockListView(StockPageView):
    """The stock list. On a wide screen the page also shows the chosen line beside the list.

    ``?item=<id>`` names the line shown in that pane (the first one by default). With
    ``fragment=1`` only the pane is returned, for the small script that swaps it in place.
    """

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        wanted = request.GET.get("where", "")
        where = wanted if wanted in {place.value for place in StorageLocation} else ""
        places = [(place.value, LOCATION_LABELS[place]) for place in StorageLocation]
        only = request.GET.get("use", "")
        everything = queries.stock_for_household(self.household)
        panel = StockFilter.from_params(request.GET)
        rows = filter_stock(everything, panel)
        asked = request.GET.get("item", "")
        selected = next((row for row in rows if str(row.item.pk) == asked), None)
        fragment = request.GET.get("fragment") == "1"
        if fragment and asked and selected is None:
            raise Http404("No such line in this list")
        selected = selected or (rows[0] if rows else None)
        # The address of the page itself (never the fragment), so "back" lands on the same line.
        keep = {"where": where, "use": only, "item": str(selected.item.pk) if selected else ""}
        here = f"{request.path}?{urlencode({k: v for k, v in keep.items() if v})}"
        use_soon = suggestions.use_soon(self.household, only=only or None)
        return self.page(
            request,
            "inventory/_stock_pane.html" if fragment else "inventory/stock.html",
            use=only,
            rows=rows,
            panel=panel,
            grouped=group_rows(rows, panel),
            counts=facet_counts(everything, panel),
            selected=selected,
            here=here,
            where=where,
            places=places,
            use_soon=use_soon,
            to_review=len(matching.suggestions(self.household)),
            show_all_url=f"{request.path}?where={where}" if where else request.path,
        )


# --- One line --------------------------------------------------------------------------------


class ItemView(StockPageView):
    """Base for pages about one stock line of this household (404 for any other)."""

    offline_queue = False  # set on the quick actions that may be saved offline

    def get_item(self) -> StockItem:
        return get_object_or_404(
            StockItem.objects.select_related("food"),
            pk=self.kwargs["item_id"],
            household=self.household,
        )

    @staticmethod
    def unit_label(item: StockItem) -> str | None:
        return str(_("portions")) if item.food.is_portions else None

    def form_page(self, request: HttpRequest, item: StockItem, **context: Any) -> HttpResponse:
        back = self.came_from(request, self.stock_url)
        context.setdefault("back_url", back)
        context.setdefault("back_label", _("Stock"))
        if self.offline_queue:  # a quick action: it can be saved on the phone without signal
            context.setdefault("offline_label", context.get("heading"))
            context.setdefault("offline_next", back)
        return self.page(request, "inventory/form_page.html", item=item, **context)


class StockEditView(ItemView):
    offline_queue = True

    def _form(self, item: StockItem, data: Any = None) -> StockEntryForm:
        initial = {
            "amount": plain_decimal(item.amount) if item.amount is not None else None,
            "level": item.level,
            "location": item.location,
            "expiry_date": item.expiry_date,
            "note": item.note,
        }
        form = StockEntryForm(
            data,
            measure_type=item.measure_type,
            include_note=True,
            unit_label=self.unit_label(item),
        )
        if data is None:
            form.initial = {key: initial[key] for key in form.fields}
        return form

    def _page(self, request: HttpRequest, item: StockItem, form: StockEntryForm) -> HttpResponse:
        return self.form_page(
            request,
            item,
            heading=_("Edit %(name)s") % {"name": item.display_name},
            form=form,
            submit_label=_("Save"),
        )

    def get(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        return self._page(request, item, self._form(item))

    def post(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        form = self._form(item, request.POST)
        if not form.is_valid():
            return self._page(request, item, form)
        data = form.cleaned_data
        try:
            services.edit_stock(
                actor=self.user,
                household=self.household,
                item=item,
                amount=data["amount"],
                level=data["level"],
                location=data["location"],
                expiry_date=data["expiry_date"],
                note=data.get("note", ""),
            )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, item, form)
        messages.success(request, _("Saved."))
        return self.to_stock()


class StockUseView(ItemView):
    offline_queue = True

    def _page(self, request: HttpRequest, item: StockItem, form: UseForm) -> HttpResponse:
        level = item.measure_type is MeasureType.LEVEL
        buttons = (
            []
            if level
            else [{"name": "all", "value": "1", "label": _("Use all"), "css": "secondary"}]
        )
        return self.form_page(
            request,
            item,
            heading=_("Use %(name)s") % {"name": item.display_name},
            intro=_("It will go one level down.") if level else _("How much did you use?"),
            form=form,
            submit_label=_("Lower the level") if level else _("Use"),
            extra_buttons=buttons,
        )

    def _form(self, item: StockItem, data: Any = None) -> UseForm:
        form = UseForm(data, measure_type=item.measure_type, unit_label=self.unit_label(item))
        if data is None and "amount" in form.fields:
            form.initial = {"amount": plain_decimal(item.amount or Decimal(0))}
        return form

    def get(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        return self._page(request, item, self._form(item))

    def post(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        form = self._form(item, request.POST)
        everything = "all" in request.POST or item.measure_type is MeasureType.LEVEL
        if not everything and not form.is_valid():
            return self._page(request, item, form)
        try:
            removal.use_stock(
                actor=self.user,
                household=self.household,
                item=item,
                amount=None if everything else form.cleaned_data["amount"],
            )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, item, form)
        messages.success(request, _("Updated your stock."))
        return self.to_stock()


class StockMoveView(ItemView):
    offline_queue = True

    def _page(self, request: HttpRequest, item: StockItem, form: MoveForm) -> HttpResponse:
        return self.form_page(
            request,
            item,
            heading=_("Move %(name)s") % {"name": item.display_name},
            intro=_("Put it somewhere else and enter its new date, for example when freezing it."),
            form=form,
            submit_label=_("Move"),
        )

    def _form(self, item: StockItem, data: Any = None) -> MoveForm:
        form = MoveForm(data, measure_type=item.measure_type)
        if data is None:
            form.initial = {"location": item.location, "expiry_date": item.expiry_date}
        return form

    def get(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        return self._page(request, item, self._form(item))

    def post(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        form = self._form(item, request.POST)
        if not form.is_valid():
            return self._page(request, item, form)
        data = form.cleaned_data
        try:
            removal.move_stock(
                actor=self.user,
                household=self.household,
                item=item,
                location=data["location"],
                expiry_date=data["expiry_date"],
                portions=data["portions"],
            )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, item, form)
        messages.success(request, _("Moved."))
        return self.to_stock()


class StockDiscardView(ItemView):
    offline_queue = True

    def _page(self, request: HttpRequest, item: StockItem, form: DiscardForm) -> HttpResponse:
        return self.form_page(
            request,
            item,
            heading=_("Throw away %(name)s?") % {"name": item.display_name},
            intro=_("It is recorded so you can see what goes to waste."),
            form=form,
            submit_label=_("Throw away"),
            submit_class="danger",
        )

    def get(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        expired = item.expiry_date is not None and item.expiry_date < timezone.localdate()
        form = DiscardForm(
            initial={"reason": (DiscardReason.EXPIRED if expired else DiscardReason.SPOILED).value}
        )
        return self._page(request, item, form)

    def post(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        form = DiscardForm(request.POST)
        if not form.is_valid():
            return self._page(request, item, form)
        try:
            removal.discard_stock(
                actor=self.user,
                household=self.household,
                item=item,
                reason=form.cleaned_data["reason"],
            )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, item, form)
        messages.success(request, _("Thrown away."))
        return self.to_stock()


# --- History ---------------------------------------------------------------------------------


class HistoryView(StockPageView):
    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self.page(
            request, "inventory/history.html", rows=queries.history_rows(self.household)
        )
