"""Curation pages: review, promote and merge what households created. Admins only."""

from django.contrib import admin
from django.urls import URLPattern, path

from curation import views

app_name = "curation"

wrap = admin.site.admin_view

urlpatterns: list[URLPattern] = [
    path("", wrap(views.curation_list), name="list"),
    path("food/<int:pk>/promote/", wrap(views.promote_food), name="promote_food"),
    path("food/<int:pk>/merge/", wrap(views.merge_food), name="merge_food"),
    path("recipe/<int:pk>/promote/", wrap(views.promote_recipe), name="promote_recipe"),
    path("tool/promote/", wrap(views.promote_tool), name="promote_tool"),
]
