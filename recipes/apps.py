"""App configuration for recipes (catalog recipes and household custom recipes)."""

from django.apps import AppConfig


class RecipesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "recipes"
