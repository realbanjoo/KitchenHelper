"""The base of every household page: access guard, rendering, addresses and refusals."""

from typing import Any

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views import View

from core.errors import DomainError
from core.feedback import refuse
from households.errors import PermissionDeniedError
from households.mixins import HouseholdMemberRequiredMixin


class HouseholdPageView(HouseholdMemberRequiredMixin, View):
    """A page of one household.

    Subclasses set ``active_tab`` (the tab to light up) and ``url_namespace`` (the app whose
    household addresses ``url`` builds).
    """

    active_tab = ""
    url_namespace = ""

    def page(self, request: HttpRequest, template: str, **context: Any) -> HttpResponse:
        context.update(household=self.household, active_tab=self.active_tab)
        return render(request, template, context)

    def url(self, name: str, **kwargs: Any) -> str:
        return reverse(
            f"{self.url_namespace}:{name}", kwargs={"household_id": self.household.pk, **kwargs}
        )

    def came_from(self, request: HttpRequest, default: str) -> str:
        """Where "back" leads: the list state the user came from, if it is on this household."""
        target = request.GET.get("back", "")
        own = target.startswith(f"/h/{self.household.pk}/") and "//" not in target
        return target if own and "\\" not in target else default

    def fail(self, request: HttpRequest, error: DomainError) -> None:
        """A refused permission is a 404 (nothing is revealed); anything else is a message."""
        if isinstance(error, PermissionDeniedError):
            raise Http404 from error
        refuse(request, str(error))
