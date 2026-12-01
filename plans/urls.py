"""URLs for a household's plan, all under ``h/<uuid>/plan/``."""

from django.urls import path

from plans import cook_views, views

app_name = "plans"

_P = "h/<uuid:household_id>/plan"

urlpatterns = [
    path(f"{_P}/", views.PlanView.as_view(), name="plan"),
    path(f"{_P}/add/", views.AddView.as_view(), name="add"),
    path(f"{_P}/<int:entry_id>/edit/", views.EditView.as_view(), name="edit"),
    path(f"{_P}/<int:entry_id>/remove/", views.DeleteView.as_view(), name="delete"),
    path(f"{_P}/<int:entry_id>/done/", views.DoneView.as_view(), name="done"),
    path(f"{_P}/<int:entry_id>/cook/", cook_views.CookView.as_view(), name="cook"),
    path(f"{_P}/<int:entry_id>/eat/", cook_views.EatView.as_view(), name="eat"),
]
