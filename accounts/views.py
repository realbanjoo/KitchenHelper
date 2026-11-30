"""Sign-in, password change and password reset views."""

from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.http import HttpResponse
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from accounts import services
from accounts.forms import DifferentPasswordChangeForm, EmailAuthenticationForm
from accounts.models import User
from core.ratelimits import ip_key, login_email_key, rate_from_setting, reset_email_key

login_limits = [
    ratelimit(
        key=login_email_key,
        rate=rate_from_setting("RATELIMIT_LOGIN_EMAIL"),
        method="POST",
        block=True,
    ),
    ratelimit(key=ip_key, rate=rate_from_setting("RATELIMIT_LOGIN_IP"), method="POST", block=True),
]
reset_limits = [
    ratelimit(
        key=reset_email_key,
        rate=rate_from_setting("RATELIMIT_RESET_EMAIL"),
        method="POST",
        block=True,
    ),
    ratelimit(key=ip_key, rate=rate_from_setting("RATELIMIT_RESET_IP"), method="POST", block=True),
]


@method_decorator(login_limits, name="post")
class SignInView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


class ForcedPasswordChangeView(auth_views.PasswordChangeView):
    """Change the password; this also lifts the first sign-in password change requirement."""

    template_name = "accounts/password_change.html"
    form_class = DifferentPasswordChangeForm
    success_url = reverse_lazy("core:home")

    def form_valid(self, form: PasswordChangeForm) -> HttpResponse:
        response = super().form_valid(form)
        user = self.request.user
        if isinstance(user, User):
            services.clear_forced_password_change(user)
        return response


@method_decorator(reset_limits, name="post")
class PasswordResetRequestView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class PasswordResetSentView(auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class PasswordResetConfirmationView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def form_valid(self, form: SetPasswordForm) -> HttpResponse:
        response = super().form_valid(form)
        if isinstance(self.user, User):
            services.clear_forced_password_change(self.user)
        return response


class PasswordResetFinishedView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
