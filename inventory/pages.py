"""The base of every stock page."""

from django.http import HttpResponse
from django.shortcuts import redirect

from households.pages import HouseholdPageView


class StockPageView(HouseholdPageView):
    """Shared helpers for the household's stock pages."""

    active_tab = "stock"
    url_namespace = "inventory"

    @property
    def stock_url(self) -> str:
        return self.url("stock")

    def to_stock(self) -> HttpResponse:
        return redirect(self.came_from(self.request, self.stock_url))
