"""Pages for adding stock: the search, the form for a chosen food, your own foods and dishes."""

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views import View

from catalog.measures import LEVEL_CHOICES, LOCATION_LABELS, MeasureType, StorageLocation
from catalog.models import Aisle, Food, visible_foods
from core.errors import DomainError
from core.feedback import refuse
from households.mixins import HouseholdMemberRequiredMixin
from inventory import queries, services
from inventory.defaults import (
    Suggestion,
    format_quantity,
    is_default,
    suggest_dish,
    suggest_shopped,
)
from inventory.forms import DishForm, FoodForm, StockEntryForm
from inventory.pages import StockPageView
from inventory.search import Candidate, search_choices
from recipes import working_set

KNOWN_DISH_LIMIT = 10
MAX_SEARCH_LENGTH = 100


class FoodCreateView(StockPageView):
    """Create a food of the household's own ("not in the list"), then go straight to adding it."""

    def _page(self, request: HttpRequest, form: FoodForm) -> HttpResponse:
        from_recipe = self._safe_next(request)  # opened from a recipe form: go back there
        return self.page(
            request,
            "inventory/form_page.html",
            heading=_("Something that is not in the list"),
            intro=_("Only your household sees it. An admin can add it to the shared list later."),
            form=form,
            submit_label=_("Create food") if from_recipe else _("Create and add to stock"),
            back_url=from_recipe
            or reverse("inventory:add", kwargs={"household_id": self.household.pk}),
            back_label=_("Your recipe") if from_recipe else _("Add to stock"),
            offline_label=_("New food"),
            offline_next=from_recipe or self.stock_url,
            offline_creates=True,
            label_from="name",
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        form = FoodForm(initial={"default_location": StorageLocation.PANTRY.value})
        return self._page(request, form)

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        form = FoodForm(request.POST)
        if not form.is_valid():
            return self._page(request, form)
        data = form.cleaned_data
        try:
            food = services.create_food(
                actor=self.user,
                household=self.household,
                name=data["name"],
                measure_type=data["measure_type"],
                default_location=data["default_location"],
                default_shelf_life_days=data["shelf_life_days"],
                aisle=data["aisle"] or Aisle.OTHER.value,
            )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, form)
        target = self._safe_next(request)
        if target:
            return redirect(target)
        return redirect("inventory:add_food", household_id=self.household.pk, food_id=food.pk)

    def _safe_next(self, request: HttpRequest) -> str:
        """Where to go afterwards: only this household's own recipe pages, never elsewhere."""
        target = request.GET.get("next", "")
        prefix = f"/h/{self.household.pk}/recipes/"
        if target.startswith(prefix) and url_has_allowed_host_and_scheme(
            target, allowed_hosts=None
        ):
            return target
        return ""


class DishAddView(StockPageView):
    """A bought or hand-entered dish, counted in portions."""

    def _known(self) -> list[Food]:
        """The household's own dishes (foods counted in portions), the newest first."""
        dishes = Food.objects.filter(
            household=self.household, measure_type=MeasureType.PORTIONS
        ).order_by("-id")
        return list(dishes[:KNOWN_DISH_LIMIT])

    def _page(self, request: HttpRequest, form: DishForm) -> HttpResponse:
        return self.page(
            request,
            "inventory/dish_form.html",
            heading=_("Add a dish"),
            intro=_("A ready meal you bought, or something you cooked and want to keep track of."),
            form=form,
            submit_label=_("Add to stock"),
            known_dishes=self._known(),
            offline_label=_("Add a dish"),
            offline_next=self.stock_url,
            offline_creates=True,
            label_from="name",
            back_url=reverse("inventory:add", kwargs={"household_id": self.household.pk}),
            back_label=_("Add to stock"),
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        suggestion = suggest_dish()
        initial: dict[str, object] = {
            "portions": suggestion.amount,
            "location": suggestion.location.value,
        }
        known_id = request.GET.get("known", "")
        known = (
            Food.objects.filter(
                household=self.household, measure_type=MeasureType.PORTIONS, pk=int(known_id)
            ).first()
            if known_id.isascii() and known_id.isdigit() and len(known_id) < 12
            else None
        )
        if known is not None:
            initial["name"] = known.name_en
        return self._page(request, DishForm(initial=initial))

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        form = DishForm(request.POST)
        if not form.is_valid():
            return self._page(request, form)
        data = form.cleaned_data
        try:
            services.add_dish(
                actor=self.user,
                household=self.household,
                name=data["name"],
                portions=data["portions"],
                location=data["location"],
                expiry_date=data["expiry_date"],
            )
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, form)
        messages.success(request, _("Added %(what)s.") % {"what": data["name"]})
        return redirect(self.stock_url)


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
        foods = working_set.working_set(self.household)
        etag = f'"{working_set.working_set_digest(foods)}"'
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
            recent=[] if query else queries.recent_foods(self.household),
            form=form,
            levels=LEVEL_CHOICES,
            places=[(place.value, LOCATION_LABELS[place]) for place in StorageLocation],
        )

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return self._page(request, request.GET.get("q", "").strip()[:MAX_SEARCH_LENGTH])

    def _known_food(self, request: HttpRequest) -> Food | None:
        """The food chosen by id (404 if it is not this household's to use), or None."""
        wanted = request.POST.get("food", "")
        if not wanted:
            return None
        found = Food.objects.filter(visible_foods(self.household), always_available=False)
        return get_object_or_404(
            found, pk=int(wanted) if wanted.isascii() and wanted.isdigit() else 0
        )

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        """Add stock by food id or, for foods made on the phone, by name."""
        target = self._known_food(request)
        name = request.POST.get("food_name", "").strip()
        if target is None and not request.POST.get("measure_type"):
            # No measure sent: the name must mean a food that already exists.
            target = services.food_by_name(actor=self.user, household=self.household, name=name)
        try:
            measure = MeasureType(
                target.measure_type if target else request.POST.get("measure_type", "")
            )
        except ValueError:
            refuse(request, _("Choose how the food is measured."))
            return self._page(request, name)
        form = StockEntryForm(request.POST, measure_type=measure)
        if not form.is_valid():
            return self._page(request, name, form)
        data = form.cleaned_data
        details = {
            "actor": self.user,
            "household": self.household,
            "amount": data["amount"],
            "level": data["level"],
            "location": data["location"],
            "expiry_date": data["expiry_date"],
        }
        try:
            if target is not None:
                item = services.add_stock(food=target, **details)
            else:
                item = services.add_stock_by_name(name=name, measure_type=measure, **details)
        except DomainError as error:
            self.fail(request, error)
            return self._page(request, name, form)
        what = f"{format_quantity(measure, item.amount, data['level'])} {item.food.display_name}"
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
            extra_buttons=[
                {
                    "name": "another",
                    "value": "1",
                    "css": "secondary",
                    "label": _("Add and add another"),
                }
            ],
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
        if request.POST.get("another"):
            return redirect(self.url("add"))
        return self.to_stock()
