"""URLs for a household's grocery list, all under ``h/<uuid>/groceries/``."""

from django.urls import path

from groceries import views

app_name = "groceries"

_G = "h/<uuid:household_id>/groceries"

urlpatterns = [
    path(f"{_G}/", views.GroceriesView.as_view(), name="list"),
    path(f"{_G}/own/add/", views.ManualAddView.as_view(), name="manual_add"),
    path(f"{_G}/own/clear/", views.ManualClearView.as_view(), name="manual_clear"),
    path(f"{_G}/own/<int:pk>/toggle/", views.ManualToggleView.as_view(), name="manual_toggle"),
    path(f"{_G}/own/<int:pk>/remove/", views.ManualRemoveView.as_view(), name="manual_remove"),
    path(f"{_G}/shop/", views.ShopView.as_view(), name="shop"),
]
