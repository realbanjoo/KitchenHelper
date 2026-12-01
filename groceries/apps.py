"""App configuration for groceries (what the household has to buy, worked out from the plan)."""

from django.apps import AppConfig


class GroceriesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "groceries"
