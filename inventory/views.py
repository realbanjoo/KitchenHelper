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
from catalog.measures import MeasureType, step_amount
from core.errors import DomainError
from inventory import queries, removal, services
from inventory.defaults import (
    plain_decimal,
)
from inventory.forms import DiscardForm, MoveForm, StockEntryForm, UseForm
from inventory.models import DiscardReason, StockItem
from inventory.pages import StockPageView
from inventory.stock_filter import (
    StockFilter,
    facet_counts,
    filter_stock,
    group_rows,
    panel_facets,
)
from suggestions import queries as suggestions

# --- The list --------------------------------------------------------------------------------


class StockListView(StockPageView):
    """The stock table with its filter panel.

    Filters, grouping, sort and density are plain GET parameters (see ``StockFilter``), so the
    page works without JavaScript.
    """

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        only = request.GET.get("use", "")
        everything = queries.stock_for_household(self.household)
        panel = StockFilter.from_params(request.GET)
        rows = filter_stock(everything, panel)
        counts = facet_counts(everything, panel)
        use_soon = suggestions.use_soon(self.household, only=only or None)
        keep = [(k, v) for k, v in request.GET.lists() if k != "use"]
        base = urlencode([(k, item) for k, values in keep for item in values])
        return self.page(
            request,
            "inventory/stock.html",
            use=only,
            rows=rows,
            panel=panel,
            facets=panel_facets(panel, counts),
            grouped=group_rows(rows, panel),
            counts=counts,
            group_choices=[
                ("aisle", _("Category")),
                ("place", _("Place")),
                ("expiry", _("Expiry")),
                ("none", _("None")),
            ],
            sort_choices=[("expiry", _("Expiry")), ("name", _("Name")), ("place", _("Place"))],
            here=request.get_full_path(),
            use_url=f"{request.path}?{base + '&' if base else ''}use=",
            use_soon=use_soon,
            to_review=len(matching.suggestions(self.household)),
            show_all_url=f"{request.path}?{base}" if base else request.path,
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


class StockStepView(ItemView):
    """The − and + buttons of a stock row: use a little, or add a little to the same line."""

    offline_queue = True

    def post(self, request: HttpRequest, household_id: Any, item_id: int) -> HttpResponse:
        item = self.get_item()
        direction = request.POST.get("direction", "")
        if direction not in {"down", "up"}:
            raise Http404("Unknown direction")
        level = item.measure_type is MeasureType.LEVEL
        current = item.amount or Decimal(0)
        step = None if level else step_amount(item.measure_type, current)
        try:
            if direction == "down":
                removal.use_stock(
                    actor=self.user,
                    household=self.household,
                    item=item,
                    amount=None if level or step is None else min(step, current),
                )
            else:
                services.adjust_amount(
                    actor=self.user, household=self.household, item=item, amount=step
                )
        except DomainError as error:
            self.fail(request, error)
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
