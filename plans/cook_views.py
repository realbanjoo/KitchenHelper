"""Pages for cooking an item and eating a prepared dish. Written in the next step."""

from django.http import HttpRequest, HttpResponse

from plans.views import PlanPageView


class CookView(PlanPageView):
    def get(self, request: HttpRequest, household_id: object, entry_id: int) -> HttpResponse:
        return HttpResponse(status=501)


class EatView(PlanPageView):
    def get(self, request: HttpRequest, household_id: object, entry_id: int) -> HttpResponse:
        return HttpResponse(status=501)
