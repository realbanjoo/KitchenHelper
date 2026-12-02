"""Core views: home redirect, health check, web app manifest and service worker."""

import logging
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from django.views.i18n import set_language as django_set_language

logger = logging.getLogger(__name__)

SERVICE_WORKER_SCRIPT = (Path(__file__).parent / "static" / "core" / "sw.js").read_text()


def home(request: HttpRequest) -> HttpResponseRedirect:
    """Send signed-in users to their households and everyone else to the sign-in page."""
    target = settings.LOGIN_REDIRECT_URL if request.user.is_authenticated else settings.LOGIN_URL
    return redirect(target)


def healthz(request: HttpRequest) -> JsonResponse:
    """Report whether the app and its database are reachable (no sign-in needed)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("health check failed")
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


def manifest(request: HttpRequest) -> JsonResponse:
    """Web app manifest that lets browsers install KitchenHelper like an app."""
    data = {
        "name": "KitchenHelper",
        "short_name": "KitchenHelper",
        "description": _("Inventory, recipes, meal plans and grocery lists for your household."),
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#2f7d4f",
        "icons": [
            {"src": static("core/icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("core/icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


@require_POST
def set_language(request: HttpRequest) -> HttpResponse:
    """Switch the interface language, and remember it on the account of a signed-in user."""
    response = django_set_language(request)
    code = request.POST.get("language", "")
    if request.user.is_authenticated and code in dict(settings.LANGUAGES):
        get_user_model().objects.filter(pk=request.user.pk).update(language=code)
    return response


def service_worker(request: HttpRequest) -> HttpResponse:
    """Serve the service worker from the site root so it can control the whole origin."""
    response = HttpResponse(SERVICE_WORKER_SCRIPT, content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    return response


def offline(request: HttpRequest) -> HttpResponse:
    """What the service worker shows when a page that was never saved is asked for offline."""
    # Standalone and the same for everyone: the worker saves one copy for all users of a phone.
    return HttpResponse(render_to_string("core/offline.html"))


@login_required
def sync(request: HttpRequest) -> HttpResponse:
    """The changes saved on this phone while offline, and a button to send them. The list itself
    is drawn by offline-queue.js from what the phone holds; the server knows nothing of it."""
    return render(request, "core/sync.html")


def server_error(request: HttpRequest) -> HttpResponse:
    """The 500 page: no sign-in, database or site menu, since any of them may be the fault."""
    return HttpResponse(render_to_string("500.html"), status=500)
