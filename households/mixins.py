"""The household access guard that every household page uses."""

from typing import Any

from django.contrib.auth.views import redirect_to_login
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404

from accounts.models import User
from households import services
from households.models import Household, Membership, Role


class HouseholdMemberRequiredMixin:
    """Let a view serve a household only to its members and to admins.

    The household comes from ``<uuid:household_id>`` in the URL. Anyone else, including
    visitors to a household that does not exist, gets a plain 404 so nothing is revealed
    about which households exist. Views read ``self.household``, ``self.membership`` and
    ``self.can_moderate`` once the request has passed the guard.
    """

    household_url_kwarg = "household_id"
    household: Household
    membership: Membership | None
    can_moderate: bool
    user: User

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        user = request.user
        if not user.is_authenticated or not isinstance(user, User):
            return redirect_to_login(request.get_full_path())
        self.user = user
        self.household = get_object_or_404(Household, pk=kwargs[self.household_url_kwarg])
        self.membership = services.get_membership(household=self.household, user=user)
        if self.membership is None and not user.is_admin:
            raise Http404("No household found")
        self.can_moderate = services.can_manage(actor=user, household=self.household)
        return super().dispatch(request, *args, **kwargs)  # type: ignore[misc]

    @property
    def is_moderator(self) -> bool:
        return self.membership is not None and self.membership.role == Role.MODERATOR
