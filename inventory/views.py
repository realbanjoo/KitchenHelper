"""Stock pages: the list, adding, editing, using, moving and discarding."""

from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy
from django.views import View

from catalog import queries as catalog_queries
from catalog.measures import MeasureType, StorageLocation
from catalog.models import Food, visible_foods
from core.errors import DomainError
from households.errors import PermissionDeniedError
from households.mixins import HouseholdMemberRequiredMixin
from inventory import queries, removal, services
from inventory.defaults import (
    Suggestion,
    format_quantity,
    is_default,
    plain_decimal,
    suggest_shopped,
)
from inventory.forms import LEVEL_CHOICES, DiscardForm, MoveForm, StockEntryForm, UseForm
from inventory.models import DiscardReason, StockItem
from inventory.search import Candidate, search_choices

MAX_SEARCH_LENGTH = 100
LOCATION_LABELS = {
    StorageLocation.FRIDGE: _lazy("Fridge"),
    StorageLocation.FREEZER: _lazy("Freezer"),
    StorageLocation.CELLAR: _lazy("Cellar"),
    StorageLocation.PANTRY: _lazy("Pantry"),
}


class StockPageView(HouseholdMemberRequiredMixin, View):
    """Shared helpers for the household's stock pages."""

    active_tab = "stock"

    def page(self, request: HttpRequest, template: str, **context: Any) -> HttpResponse:
        context.update(household=self.household, active_tab=self.active_tab)
        return render(request, template, context)

    @property
    def stock_url(self) -> str:
        return reverse("inventory:stock", kwargs={"household_id": self.household.pk})

    def to_stock(self) -> HttpResponse:
        return redirect(self.stock_url)

    def fail(self, request: HttpRequest, error: DomainError) -> None:
        if isinstance(error, PermissionDeniedError):
            raise PermissionDenied from error
        messages.error(request, str(error))


# --- The list --------------------------------------------------------------------------------


class StockListView(StockPageView):
    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        wanted = request.GET.get("where", "")
        where = wanted if wanted in {place.value for place in StorageLocation} else ""
        places = [(place.value, LOCATION_LABELS[place]) for place in StorageLocation]
        # Imported here: inventory never depends on recipes or plans at import time.
        from suggestions import queries as suggestions

        return self.page(
            request,
            "inventory/stock.html",
            rows=queries.stock_for_household(self.household, location=where or None),
            where=where,
            places=places,
            use_soon=suggestions.use_soon(self.household, only=request.GET.get("use")),
            show_all_url=f"{request.path}?where={where}" if where else request.path,
        )


# --- Adding ----------------------------------------------------------------------------------


def _candidates(household: Any) -> list[Candidate]:
    foods = Food.objects.filter(visible_foods(household))
    return [
        Candidate(
            "catalog" if food.is_catalog else "household",
            str(food.pk),
            food.name_en,
            food.name_fr,
            food.get_default_location_display(),
            food.always_available,
        )
        for food in foods
    ]


class FoodsJsonView(HouseholdMemberRequiredMixin, View):
    """The household's saved food list for the phone: used foods, own foods and the essentials."""

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        foods = catalog_queries.working_set(self.household)
        etag = f'"{catalog_queries.working_set_digest(foods)}"'
        if request.headers.get("If-None-Match") == etag:
            response: HttpResponse = HttpResponseNotModified()
        else:
            response = JsonResponse({"foods": foods})
        response["ETag"] = etag
        response["Cache-Control"] = "private, no-cache"
        return response


class AddSearchView(StockPageView):
    """Search the foods, or (with JavaScript) pick from the saved list, then add."""

    def _page(self, request: HttpRequest, query: str, form: Any = None) -> HttpResponse:
        choices = search_choices(
            query=query,
            language=translation.get_language(),
            candidates=_candidates(self.household),
        )
        return self.page(
            request,
            "inventory/add_search.html",
            q=query,
            choices=choices,
            form=form,
            levels=LEVEL_CHOICES,
            places=[(place.value, LOCATION_LABELS[place]) for place in StorageLocation],
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self._page(request, request.GET.get("q", "").strip()[:MAX_SEARCH_LENGTH])

    def _food(self, request: HttpRequest) -> Food | None:
        """The food named by ``food`` (an id) or ``food_name``; None when a new one is needed."""
        wanted = request.POST.get("food", "")
        if wanted:
            found = Food.objects.filter(visible_foods(self.household), always_available=False)
            return get_object_or_404(found, pk=int(wanted) if wanted.isdigit() else 0)
        name = request.POST.get("food_name", "").strip()
        return services.food_by_name(actor=self.user, household=self.household, name=name)

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        """Add stock by food id or, for foods made on the phone, by name."""
        target = self._food(request)
        name = request.POST.get("food_name", "").strip()
        try:
            measure = MeasureType(
                target.measure_type if target else request.POST.get("measure_type", "")
            )
        except ValueError:
            messages.error(request, _("Choose how the food is measured."))
            return self._page(request, name)
        if target is not None and target.always_available:
            raise Http404("Always available")
        form = StockEntryForm(request.POST, measure_type=measure)
        if not form.is_valid():
            return self._page(request, name, form)
        data = form.cleaned_data
        try:
            with transaction.atomic():
                food = target or services.create_food(
                    actor=self.user,
                    household=self.household,
                    name=name,
                    measure_type=measure,
                    default_location=data["location"],
                )
                item = services.add_stock(
                    actor=self.user,
                    household=self.household,
                    food=food,
                    amount=data["amount"],
                    level=data["level"],
                    location=data["location"],
                    expiry_date=data["expiry_date"],
                )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, name, form)
        what = f"{format_quantity(measure, item.amount, data['level'])} {food.display_name}"
        messages.success(request, _("Added %(what)s.") % {"what": what.strip()})
        return self.to_stock()


class AddStockView(StockPageView):
    """Pre-filled form for some food just bought; saving the defaults is one tap."""

    def target(self) -> Food:
        return get_object_or_404(
            Food.objects.filter(visible_foods(self.household)),
            pk=self.kwargs["food_id"],
            always_available=False,
        )

    def suggestion(self, target: Food) -> Suggestion:
        return suggest_shopped(
            measure_type=MeasureType(target.measure_type),
            default_location=target.default_location,
            default_shelf_life_days=target.default_shelf_life_days,
            default_pack_size=target.default_pack_size,
            today=timezone.localdate(),
        )

    def _render(self, request: HttpRequest, target: Food, form: Any) -> HttpResponse:
        return self.page(
            request,
            "inventory/form_page.html",
            heading=_("Add %(name)s") % {"name": target.display_name},
            intro=_("Filled in with the usual values. Change anything, or just tap Add."),
            form=form,
            submit_label=_("Add to stock"),
            back_url=reverse("inventory:add", kwargs={"household_id": self.household.pk}),
            back_label=_("Add to stock"),
        )

    def get(self, request: HttpRequest, household_id: Any, **kwargs: Any) -> HttpResponse:
        target = self.target()
        form = StockEntryForm(
            measure_type=MeasureType(target.measure_type), initial_from=self.suggestion(target)
        )
        return self._render(request, target, form)

    def post(self, request: HttpRequest, household_id: Any, **kwargs: Any) -> HttpResponse:
        target = self.target()
        measure = MeasureType(target.measure_type)
        form = StockEntryForm(request.POST, measure_type=measure)
        if not form.is_valid():
            return self._render(request, target, form)
        data = form.cleaned_data
        try:
            item = services.add_stock(
                actor=self.user,
                household=self.household,
                food=target,
                amount=data["amount"],
                level=data["level"],
                location=data["location"],
                expiry_date=data["expiry_date"],
                accepted_default=is_default(
                    self.suggestion(target),
                    amount=data["amount"],
                    level=data["level"],
                    location=data["location"],
                    expiry_date=data["expiry_date"],
                ),
            )
        except DomainError as error:
            self.fail(request, error)
            return self._render(request, target, form)
        what = f"{format_quantity(measure, item.amount, data['level'])} {target.display_name}"
        messages.success(request, _("Added %(what)s.") % {"what": what.strip()})
        return self.to_stock()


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
        context.setdefault("back_url", self.stock_url)
        context.setdefault("back_label", _("Stock"))
        if self.offline_queue:  # a quick action: it can be saved on the phone without signal
            context.setdefault("offline_label", context.get("heading"))
            context.setdefault("offline_next", self.stock_url)
        return self.page(request, "inventory/form_page.html", item=item, **context)


class StockEditView(ItemView):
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
