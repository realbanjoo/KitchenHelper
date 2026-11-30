"""URLs of the core app."""

from django.urls import path
from django.views.decorators.http import require_POST
from django.views.i18n import set_language

from core import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("healthz", views.healthz, name="healthz"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("i18n/setlang/", require_POST(set_language), name="set_language"),
]
