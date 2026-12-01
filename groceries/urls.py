"""URLs for a household's grocery list, all under ``h/<uuid>/groceries/``."""

from django.urls import path

from groceries import views

app_name = "groceries"

_G = "h/<uuid:household_id>/groceries"

urlpatterns = [
    path(f"{_G}/", views.GroceriesView.as_view(), name="list"),
    path(f"{_G}/shop/", views.ShopView.as_view(), name="shop"),
]
