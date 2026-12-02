"""App configuration for suggestions (what to cook or eat soon, from stock and the plan)."""

from django.apps import AppConfig


class SuggestionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "suggestions"
