"""URLs for a household's stock and tools, all under ``h/<uuid>/``."""

from django.urls import path

from inventory import views

app_name = "inventory"

_H = "h/<uuid:household_id>"

urlpatterns = [
    path(f"{_H}/stock/", views.StockListView.as_view(), name="stock"),
    path(f"{_H}/stock/add/", views.AddSearchView.as_view(), name="add"),
    path(f"{_H}/stock/add/i/<str:key>/", views.AddCatalogView.as_view(), name="add_catalog"),
    path(f"{_H}/stock/add/c/<int:custom_id>/", views.AddCustomView.as_view(), name="add_custom"),
    path(f"{_H}/stock/<int:item_id>/edit/", views.StockEditView.as_view(), name="edit"),
    path(f"{_H}/stock/<int:item_id>/used/", views.StockUseView.as_view(), name="used"),
    path(f"{_H}/stock/<int:item_id>/move/", views.StockMoveView.as_view(), name="move"),
    path(f"{_H}/stock/<int:item_id>/discard/", views.StockDiscardView.as_view(), name="discard"),
]
