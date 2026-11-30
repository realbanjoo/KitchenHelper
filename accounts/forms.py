"""Forms for sign-in, password change and the admin site."""

from typing import Any

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserChangeForm,
    UserCreationForm,
)
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from accounts.services import other_active_admin_exists


class EmailAuthenticationForm(AuthenticationForm):
    """Sign in with an email address (letter case does not matter)."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": _("Email or password is not right."),
    }

    username = forms.EmailField(
        label=_("Email address"),
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # Phone keyboards label the Enter key from this: "Next" after the email, "Go" to sign in.
        self.fields["username"].widget.attrs["enterkeyhint"] = "next"
        self.fields["password"].widget.attrs["enterkeyhint"] = "go"

    def clean_username(self) -> str:
        return str(self.cleaned_data["username"]).strip().lower()


class DifferentPasswordChangeForm(PasswordChangeForm):
    """Password change that refuses to keep the current password."""

    def clean_new_password1(self) -> str:
        new_password = str(self.cleaned_data["new_password1"])
        if new_password == self.cleaned_data.get("old_password"):
            raise forms.ValidationError(
                _("Choose a password that is different from the current one.")
            )
        return new_password


class AdminUserChangeForm(UserChangeForm):
    """Edit an account in the admin site. The last active admin cannot lose admin rights."""

    class Meta:
        model = User
        fields = "__all__"

    def clean(self) -> dict[str, object]:
        cleaned = super().clean() or {}
        user = self.instance
        if user.pk and user.is_admin and user.is_active:
            keeps_admin_rights = all(
                cleaned.get(flag, True) for flag in ("is_active", "is_staff", "is_superuser")
            )
            if not keeps_admin_rights and not other_active_admin_exists(user):
                raise forms.ValidationError(_("There must always be at least one active admin."))
        return dict(cleaned)


class AdminUserCreationForm(UserCreationForm):
    """Create an account from the admin site with an email address and a display name."""

    class Meta:
        model = User
        fields = ("email", "display_name")
        widgets = {"email": forms.EmailInput(attrs={"autofocus": True})}
