"""Admin site tools for users: block, unblock, promote and hand out reset links."""

from typing import cast

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.db.models import QuerySet
from django.forms import ModelForm
from django.http import HttpRequest
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from accounts import services
from accounts.forms import AdminUserChangeForm, AdminUserCreationForm
from accounts.models import User
from core.errors import DomainError


def _actor(request: HttpRequest) -> User:
    return cast(User, request.user)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    form = AdminUserChangeForm
    add_form = AdminUserCreationForm
    ordering = ("email",)
    list_display = (
        "email",
        "display_name",
        "is_active",
        "is_staff",
        "is_superuser",
        "must_change_password",
        "date_joined",
    )
    list_filter = ("is_active", "is_staff", "is_superuser", "language")
    search_fields = ("email", "display_name")
    readonly_fields = ("last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (gettext_lazy("Profile"), {"fields": ("display_name", "language")}),
        (
            gettext_lazy("Access"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "must_change_password",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (gettext_lazy("Dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {"classes": ("wide",), "fields": ("email", "display_name", "password1", "password2")},
        ),
    )
    actions = ["block_users", "unblock_users", "promote_to_admin", "show_reset_link"]

    def has_manage_permission(self, request: HttpRequest) -> bool:
        """The user actions are for admins (superusers) only."""
        return bool(request.user.is_superuser)

    def has_delete_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        """Accounts are blocked, never deleted: deleting one could leave a household with no
        moderator, and would remove the person's history."""
        return False

    def save_model(self, request: HttpRequest, obj: User, form: ModelForm, change: bool) -> None:
        if not change:
            obj.must_change_password = True  # accounts made here choose their own password
        super().save_model(request, obj, form, change)

    @admin.action(description=gettext_lazy("Block selected users"), permissions=["manage"])
    def block_users(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        done = 0
        for target in queryset:
            try:
                services.block_user(actor=_actor(request), target=target)
            except DomainError as error:
                self.message_user(request, str(error), level=messages.ERROR)
            else:
                done += 1
        if done:
            self.message_user(
                request,
                ngettext("%(count)d user blocked.", "%(count)d users blocked.", done)
                % {"count": done},
            )

    @admin.action(description=gettext_lazy("Unblock selected users"), permissions=["manage"])
    def unblock_users(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        for target in queryset:
            services.unblock_user(actor=_actor(request), target=target)
        self.message_user(request, _("Selected users can sign in again."))

    @admin.action(
        description=gettext_lazy("Promote selected users to admin"), permissions=["manage"]
    )
    def promote_to_admin(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        for target in queryset:
            services.promote_to_admin(actor=_actor(request), target=target)
        self.message_user(request, _("Selected users are now admins."))

    @admin.action(description=gettext_lazy("Show a password reset link"), permissions=["manage"])
    def show_reset_link(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        for target in queryset:
            link = services.build_reset_link(request, target)
            self.message_user(request, f"{target.email}: {link}", level=messages.WARNING)
