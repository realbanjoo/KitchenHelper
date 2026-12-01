"""URLs for households, members and invitation links."""

from django.urls import path

from households import views

app_name = "households"

urlpatterns = [
    path("households/", views.HouseholdListView.as_view(), name="list"),
    path("households/new/", views.HouseholdCreateView.as_view(), name="create"),
    path("h/<uuid:household_id>/", views.HouseholdDetailView.as_view(), name="detail"),
    path("h/<uuid:household_id>/more/", views.MoreView.as_view(), name="more"),
    path("h/<uuid:household_id>/invite/", views.InviteCreateView.as_view(), name="invite"),
    path("h/<uuid:household_id>/leave/", views.LeaveView.as_view(), name="leave"),
    path(
        "h/<uuid:household_id>/members/<int:user_id>/promote/",
        views.MemberActionView.as_view(action="promote"),
        name="promote",
    ),
    path(
        "h/<uuid:household_id>/members/<int:user_id>/demote/",
        views.MemberActionView.as_view(action="demote"),
        name="demote",
    ),
    path(
        "h/<uuid:household_id>/members/<int:user_id>/remove/",
        views.MemberActionView.as_view(action="remove"),
        name="remove",
    ),
    path("join/<str:token>/", views.JoinView.as_view(), name="join"),
]
