"""Pages for the household's tool list."""

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _

from catalog.models import Tool
from core.errors import DomainError
from inventory import tools
from inventory.models import OwnedTool
from inventory.views import StockPageView, _user


class ToolPageView(StockPageView):
    active_tab = "tools"

    @property
    def tools_url(self) -> str:
        return reverse("inventory:tools", kwargs={"household_id": self.household.pk})

    def to_tools(self) -> HttpResponse:
        return redirect(self.tools_url)


class ToolsView(ToolPageView):
    def get(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        rows = tools.tools_for_household(self.household)
        catalog_rows = [row for row in rows if not row.custom]
        return self.page(
            request,
            "inventory/tools.html",
            rows=rows,
            owned_count=sum(1 for row in catalog_rows if row.owned),
            total_count=len(catalog_rows),
        )


class ToolToggleView(ToolPageView):
    http_method_names = ["post"]

    def post(self, request: HttpRequest, household_id: Any, key: str) -> HttpResponse:
        tool = get_object_or_404(Tool, key=key)
        owned = OwnedTool.objects.filter(household=self.household, tool=tool).exists()
        try:
            tools.set_tool_owned(
                actor=_user(request), household=self.household, tool=tool, owned=not owned
            )
        except DomainError as error:
            self.fail(request, error)
        return self.to_tools()


class ToolAddView(ToolPageView):
    http_method_names = ["post"]

    def post(self, request: HttpRequest, household_id: Any) -> HttpResponse:
        try:
            tools.add_custom_tool(
                actor=_user(request), household=self.household, name=request.POST.get("name", "")
            )
        except DomainError as error:
            self.fail(request, error)
        else:
            messages.success(request, _("Tool added."))
        return self.to_tools()


class ToolRemoveView(ToolPageView):
    http_method_names = ["post"]

    def post(self, request: HttpRequest, household_id: Any, tool_id: int) -> HttpResponse:
        try:
            tools.remove_custom_tool(
                actor=_user(request), household=self.household, tool_id=tool_id
            )
        except DomainError as error:
            self.fail(request, error)
        return self.to_tools()
