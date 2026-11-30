"""Create the first admin from KH_ADMIN_* environment variables when no admin exists."""

from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts import services
from kitchenhelper import env


class Command(BaseCommand):
    help = "Create the first admin from KH_ADMIN_EMAIL, KH_ADMIN_NAME and KH_ADMIN_PASSWORD."

    def handle(self, *args: Any, **options: Any) -> None:
        user_model = get_user_model()
        if user_model.objects.filter(is_staff=True, is_superuser=True).exists():
            self.stdout.write("An admin already exists; nothing to do.")
            return

        try:
            email = env.required("KH_ADMIN_EMAIL")
            password = env.required("KH_ADMIN_PASSWORD")
        except ImproperlyConfigured as error:
            raise CommandError(str(error)) from error
        display_name = env.optional("KH_ADMIN_NAME", "Admin")
        # Switched off only for throwaway preview servers whose password is a saved secret.
        must_change = env.flag("KH_ADMIN_MUST_CHANGE_PASSWORD", True)

        candidate = user_model(email=email, display_name=display_name)
        try:
            validate_password(password, candidate)
        except ValidationError as error:
            # The messages describe the rule that failed; they never contain the password.
            raise CommandError(
                "KH_ADMIN_PASSWORD is not strong enough: " + " ".join(error.messages)
            ) from error

        services.create_admin(
            email=email,
            display_name=display_name,
            password=password,
            must_change_password=must_change,
        )
        note = " A password change is required at first sign-in." if must_change else ""
        self.stdout.write(f"Admin account created for {email.lower()}.{note}")
