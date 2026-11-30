"""Forms for sign-in, password change and the admin site."""

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserChangeForm,
    UserCreationForm,
)
from django.utils.translation import gettext_lazy as _

from accounts.models import User


class EmailAuthenticationForm(AuthenticationForm):
    """Sign in with an email address (letter case does not matter)."""

    username = forms.EmailField(
        label=_("Email address"),
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )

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
    """Edit an account in the admin site."""

    class Meta:
        model = User
        fields = "__all__"


class AdminUserCreationForm(UserCreationForm):
    """Create an account from the admin site with an email address and a display name."""

    class Meta:
        model = User
        fields = ("email", "display_name")
        widgets = {"email": forms.EmailInput(attrs={"autofocus": True})}
