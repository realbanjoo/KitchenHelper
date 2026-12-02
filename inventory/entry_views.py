"""Pages for adding food that is not in the list: a food of the household's own, and dishes."""

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _

from catalog.measures import MeasureType, StorageLocation
from catalog.models import Aisle, Food
from core.errors import DomainError
from inventory import services
from inventory.defaults import suggest_dish
from inventory.forms import DishForm, FoodForm
from inventory.views import StockPageView

KNOWN_DISH_LIMIT = 10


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
