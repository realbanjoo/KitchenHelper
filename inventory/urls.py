"""URLs for a household's stock and tools, all under ``h/<uuid>/``."""

from django.urls import path

from inventory import entry_views, review_views, tool_views, views

app_name = "inventory"

_H = "h/<uuid:household_id>"

urlpatterns = [
    path(f"{_H}/stock/", views.StockListView.as_view(), name="stock"),
    path(f"{_H}/stock/add/", entry_views.AddSearchView.as_view(), name="add"),
    path(f"{_H}/foods.json", entry_views.FoodsJsonView.as_view(), name="foods_json"),
    path(f"{_H}/stock/add/f/<int:food_id>/", entry_views.AddStockView.as_view(), name="add_food"),
    path(f"{_H}/stock/<int:item_id>/edit/", views.StockEditView.as_view(), name="edit"),
    path(f"{_H}/stock/<int:item_id>/used/", views.StockUseView.as_view(), name="used"),
    path(f"{_H}/stock/<int:item_id>/step/", views.StockStepView.as_view(), name="step"),
    path(f"{_H}/stock/<int:item_id>/move/", views.StockMoveView.as_view(), name="move"),
    path(f"{_H}/stock/<int:item_id>/discard/", views.StockDiscardView.as_view(), name="discard"),
    path(
        f"{_H}/stock/food/new/",
        entry_views.FoodCreateView.as_view(),
        name="food_new",
    ),
    path(f"{_H}/stock/foods/review/", review_views.FoodReviewView.as_view(), name="food_review"),
    path(f"{_H}/stock/history/", views.HistoryView.as_view(), name="history"),
    path(f"{_H}/tools/", tool_views.ToolsView.as_view(), name="tools"),
    path(f"{_H}/tools/custom/add/", tool_views.ToolAddView.as_view(), name="tool_add"),
    path(
        f"{_H}/tools/custom/<int:tool_id>/remove/",
        tool_views.ToolRemoveView.as_view(),
        name="tool_remove",
    ),
    path(f"{_H}/tools/<str:key>/toggle/", tool_views.ToolToggleView.as_view(), name="tool_toggle"),
]
