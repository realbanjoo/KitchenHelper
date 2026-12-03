"""The base class every household page view shares."""

from typing import Any

import pytest
from django.contrib.messages.storage.fallback import FallbackStorage
from django.http import Http404
from django.test import RequestFactory

from core.errors import DomainError
from households.errors import PermissionDeniedError
from households.pages import HouseholdPageView


class DemoPage(HouseholdPageView):
    active_tab = "demo"
    url_namespace = "recipes"


def request_with_messages() -> Any:
    request = RequestFactory().get("/")
    request.session = {}  # type: ignore[assignment]
    request._messages = FallbackStorage(request)  # type: ignore[attr-defined]
    return request


@pytest.mark.django_db
def test_a_refused_member_action_is_a_404(household: Any) -> None:
    page = DemoPage()
    page.household = household
    with pytest.raises(Http404):
        page.fail(request_with_messages(), PermissionDeniedError("no"))


@pytest.mark.django_db
def test_any_other_domain_error_becomes_a_message(household: Any) -> None:
    page = DemoPage()
    page.household = household
    request = request_with_messages()
    page.fail(request, DomainError("Not possible"))
    assert [str(m) for m in request._messages] == ["Not possible"]  # type: ignore[attr-defined]


@pytest.mark.django_db
def test_url_builds_an_address_inside_the_household(household: Any) -> None:
    page = DemoPage()
    page.household = household
    assert page.url("list") == f"/h/{household.pk}/recipes/"
