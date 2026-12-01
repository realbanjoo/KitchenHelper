"""Household pages: list, create, detail, invitations and member management."""

from typing import Any

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import FormView, TemplateView
from django_ratelimit import ALL
from django_ratelimit.decorators import ratelimit

from accounts.models import User
from core.errors import DomainError
from core.ratelimits import ip_key, rate_from_setting
from households import services
from households.errors import InvalidSignUpError, InvitationError, PermissionDeniedError
from households.forms import HouseholdForm, InviteSignUpForm
from households.mixins import HouseholdMemberRequiredMixin
from households.models import Household, Membership


def _user(request: HttpRequest) -> User:
    user = request.user
    if not isinstance(user, User):  # visitors never reach these views
        raise PermissionDenied
    return user


class HouseholdListView(LoginRequiredMixin, TemplateView):
    template_name = "households/list.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        user = _user(self.request)
        context["memberships"] = (
            Membership.objects.filter(user=user)
            .select_related("household")
            .order_by("household__name")
        )
        if user.is_admin:
            context["all_households"] = Household.objects.annotate(
                member_total=Count("memberships")
            ).order_by("name")
        return context


class HouseholdCreateView(LoginRequiredMixin, FormView):
    template_name = "households/create.html"
    form_class = HouseholdForm

    def form_valid(self, form: HouseholdForm) -> HttpResponse:
        household = services.create_household(
            creator=_user(self.request), name=form.cleaned_data["name"]
        )
        messages.success(self.request, _("Household created."))
        return redirect("households:detail", household_id=household.pk)


class HouseholdDetailView(HouseholdMemberRequiredMixin, TemplateView):
    template_name = "households/detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.update(
            household=self.household,
            membership=self.membership,
            can_moderate=self.can_moderate,
            members=Membership.objects.filter(household=self.household)
            .select_related("user")
            .order_by("-role", "user__display_name"),
            viewing_as_admin=self.membership is None,
            active_tab="more",
        )
        return context


class MoreView(HouseholdMemberRequiredMixin, TemplateView):
    """The "More" tab: the pages that do not have a tab of their own."""

    template_name = "households/more.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.update(household=self.household, active_tab="more")
        return context


@method_decorator(never_cache, name="dispatch")
class InviteCreateView(HouseholdDetailView):
    """Create an invitation link and show it once, on the response to this request.

    Opening this address again with a GET (a reload, or switching language, which returns to
    the current address) shows the household page without the link.
    """

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        try:
            invitation, token = services.create_invitation(
                actor=self.user, household=self.household
            )
        except PermissionDeniedError as error:
            raise PermissionDenied from error
        link = request.build_absolute_uri(reverse("households:join", kwargs={"token": token}))
        context = self.get_context_data(invite_link=link, invite_expires=invitation.expires_at)
        return self.render_to_response(context)


class MemberActionView(HouseholdMemberRequiredMixin, View):
    """Promote, demote or remove one member.

    Changes happen on POST. Removing someone first shows a confirmation page on GET.
    """

    http_method_names = ["get", "post"]
    action = ""

    def get(self, request: HttpRequest, household_id: Any, user_id: int) -> HttpResponse:
        if self.action != "remove":
            return self.http_method_not_allowed(request)
        if not self.can_moderate:
            raise PermissionDenied
        membership = get_object_or_404(
            Membership.objects.select_related("user"), household=self.household, user_id=user_id
        )
        name = membership.user.display_name
        return render(
            request,
            "households/confirm.html",
            {
                "heading": _("Remove %(name)s?") % {"name": name},
                "message": _(
                    "%(name)s will lose access to %(household)s. They can only come back with a"
                    " new invitation link."
                )
                % {"name": name, "household": self.household.name},
                "confirm_label": _("Yes, remove"),
                "action_url": request.path,
                "back_url": reverse(
                    "households:detail", kwargs={"household_id": self.household.pk}
                ),
                "back_label": self.household.name,
            },
        )

    def post(self, request: HttpRequest, household_id: Any, user_id: int) -> HttpResponse:
        membership = get_object_or_404(Membership, household=self.household, user_id=user_id)
        actions = {
            "promote": (services.promote_to_moderator, _("%(name)s is now a moderator.")),
            "demote": (services.demote_moderator, _("%(name)s is no longer a moderator.")),
            "remove": (services.remove_member, _("%(name)s was removed from the household.")),
        }
        service, success = actions[self.action]
        try:
            service(actor=self.user, household=self.household, target=membership.user)
        except PermissionDeniedError as error:
            raise PermissionDenied from error
        except DomainError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, success % {"name": membership.user.display_name})
        return redirect("households:detail", household_id=self.household.pk)


class LeaveView(HouseholdMemberRequiredMixin, View):
    """Leave a household. Asks first (GET), leaves on POST."""

    http_method_names = ["get", "post"]

    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        return render(
            request,
            "households/confirm.html",
            {
                "heading": _("Leave %(household)s?") % {"household": self.household.name},
                "message": _("You will need a new invitation link to come back."),
                "confirm_label": _("Yes, leave"),
                "action_url": request.path,
                "back_url": reverse(
                    "households:detail", kwargs={"household_id": self.household.pk}
                ),
                "back_label": self.household.name,
            },
        )

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        try:
            services.leave_household(actor=self.user, household=self.household)
        except DomainError as error:
            messages.error(request, str(error))
            return redirect("households:detail", household_id=self.household.pk)
        messages.success(request, _("You left the household."))
        return redirect("households:list")


@method_decorator(
    ratelimit(key=ip_key, rate=rate_from_setting("RATELIMIT_INVITE_IP"), method=ALL, block=True),
    name="dispatch",
)
class JoinView(View):
    """Open an invitation link: sign up as a new person, or join as a signed-in one."""

    def _render(
        self, request: HttpRequest, token: str, form: InviteSignUpForm | None = None
    ) -> HttpResponse:
        try:
            invitation = services.peek_invitation(raw_token=token)
        except InvitationError:
            return render(request, "households/join_invalid.html", status=404)
        user = request.user
        already_member = user.is_authenticated and services.get_membership(
            household=invitation.household, user=_user(request)
        )
        return render(
            request,
            "households/join.html",
            {
                "household": invitation.household,
                "form": form or InviteSignUpForm(),
                "already_member": bool(already_member),
            },
        )

    def get(self, request: HttpRequest, token: str) -> HttpResponse:
        return self._render(request, token)

    def post(self, request: HttpRequest, token: str) -> HttpResponse:
        if request.user.is_authenticated:
            return self._join_signed_in(request, token)
        return self._sign_up(request, token)

    def _join_signed_in(self, request: HttpRequest, token: str) -> HttpResponse:
        try:
            membership = services.accept_invitation(raw_token=token, user=_user(request))
        except InvitationError:
            return render(request, "households/join_invalid.html", status=404)
        except DomainError as error:
            messages.error(request, str(error))
            return self._render(request, token)
        messages.success(request, _("You joined the household."))
        return redirect("households:detail", household_id=membership.household_id)

    def _sign_up(self, request: HttpRequest, token: str) -> HttpResponse:
        form = InviteSignUpForm(request.POST)
        if not form.is_valid():
            return self._render(request, token, form)
        try:
            user, membership = services.accept_invitation_as_new_user(
                raw_token=token,
                email=form.cleaned_data["email"],
                display_name=form.cleaned_data["display_name"],
                password=form.cleaned_data["password1"],
                language=translation.get_language() or "en",
            )
        except InvitationError:
            return render(request, "households/join_invalid.html", status=404)
        except InvalidSignUpError as error:
            form.add_error(None, str(error))
            return self._render(request, token, form)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, _("Welcome! You joined the household."))
        return HttpResponseRedirect(
            reverse("households:detail", kwargs={"household_id": membership.household_id})
        )
