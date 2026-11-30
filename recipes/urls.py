"""URLs for a household's recipes, all under ``h/<uuid>/recipes/``."""

from django.urls import path

from recipes import views

app_name = "recipes"

_R = "h/<uuid:household_id>/recipes"

urlpatterns = [
    path(f"{_R}/", views.RecipeListView.as_view(), name="list"),
    path(f"{_R}/new/", views.RecipeCreateView.as_view(), name="create"),
    path(f"{_R}/<int:recipe_id>/edit/", views.RecipeEditView.as_view(), name="edit"),
    path(f"{_R}/<int:recipe_id>/", views.RecipeDetailView.as_view(), name="detail"),
    path(f"{_R}/<int:recipe_id>/copy/", views.RecipeCopyView.as_view(), name="copy"),
    path(f"{_R}/<int:recipe_id>/delete/", views.RecipeDeleteView.as_view(), name="delete"),
]
