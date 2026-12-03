"""App configuration for catalog curation (admin tools above the household apps)."""

from django.apps import AppConfig


class CurationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "curation"
