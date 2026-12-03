"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    # The admin site's own sign-in page has no rate limit. Everyone signs in through the
    # app's page (which does), and the "next" address is kept so admins land back in /admin/.
    path(
        "admin/login/",
        RedirectView.as_view(pattern_name="accounts:login", query_string=True),
    ),
    path("admin/curation/", include("curation.urls")),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("households.urls")),
    path("", include("inventory.urls")),
    path("", include("recipes.urls")),
    path("", include("plans.urls")),
    path("", include("groceries.urls")),
    path("", include("core.urls")),
]

handler500 = "core.views.server_error"
