"""Admin site tools for households: see everything, assign moderators, delete households."""

from typing import Any

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Count, QuerySet
from django.forms.models import BaseInlineFormSet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from households.models import Household, Invitation, Membership, Role


class MembershipInlineFormSet(BaseInlineFormSet):
    """Refuse edits that would leave a household with members but no moderator."""

    def clean(self) -> None:
        super().clean()
        if any(self.errors):
            return
        remaining = [
            form.cleaned_data
            for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get("DELETE", False)
        ]
        if remaining and not any(item.get("role") == Role.MODERATOR for item in remaining):
            raise ValidationError(_("A household needs at least one moderator."))


class MembershipInline(admin.TabularInline):
    model = Membership
    formset = MembershipInlineFormSet
    fields = ("user", "role")
    extra = 0
    raw_id_fields = ("user",)


class EmptyHouseholdFilter(admin.SimpleListFilter):
    """Find households that nobody belongs to any more."""

    title = _("members")
    parameter_name = "members"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        return [("none", str(_("No members")))]

    def queryset(self, request: HttpRequest, queryset: QuerySet[Household]) -> QuerySet[Household]:
        if self.value() == "none":
            return queryset.filter(memberships__isnull=True)
        return queryset


@admin.register(Household)
class HouseholdAdmin(admin.ModelAdmin):
    list_display = ("name", "member_total", "created_at")
    list_filter = (EmptyHouseholdFilter,)
    search_fields = ("name",)
    fields = ("name", "created_by", "created_at")
    readonly_fields = ("created_at",)
    raw_id_fields = ("created_by",)
    inlines = [MembershipInline]

    def get_queryset(self, request: HttpRequest) -> QuerySet[Household]:
        queryset: QuerySet[Household] = super().get_queryset(request)
        return queryset.annotate(member_total=Count("memberships"))

    @admin.display(description=_("Members"), ordering="member_total")
    def member_total(self, obj: Household) -> int:
        return int(getattr(obj, "member_total", 0))


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    """Invitations are read-only here; an admin can delete one to cancel it."""

    list_display = ("household", "created_by", "created_at", "expires_at", "used_at")
    list_filter = ("household",)
    exclude = ("token_hash",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Invitation | None = None) -> bool:
        return False
