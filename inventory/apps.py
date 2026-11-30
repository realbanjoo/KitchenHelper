"""App configuration for inventory (household stock, custom items, dishes and tools)."""

from django.apps import AppConfig


class InventoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "inventory"
