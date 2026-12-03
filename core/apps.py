"""App configuration for the core app (shell, health check, web app manifest)."""

from django.apps import AppConfig
from django.conf import settings


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self) -> None:
        """Make sure the data folder exists (settings stay free of side effects)."""
        settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
