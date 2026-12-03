"""Tests for household pages: isolation, invitations and member management."""

import re
from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from households import services
from households.models import Household, Membership, Role

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

STRONG_PASSWORD = "invited-friend-passphrase-52"


@pytest.fixture
def ana(make_user: Callable[..., Any]) -> Any:
    return make_user(email="ana@example.org", display_name="Ana")


@pytest.fixture
def marc(make_user: Callable[..., Any]) -> Any:
    return make_user(email="marc@example.org", display_name="Marc")


@pytest.fixture
def two_households(ana: Any, marc: Any) -> tuple[Any, Any]:
    """Ana runs 'Casa Dupont'; Marc runs 'Chez Marc'. They share nothing."""
    return (
        services.create_household(creator=ana, name="Casa Dupont"),
        services.create_household(creator=marc, name="Chez Marc"),
    )


def stock(household: Any) -> str:
    """Where a household opens: the Stock tab, not the members page."""
    return reverse("inventory:stock", kwargs={"household_id": household.pk})


def detail(household: Any) -> str:
    return reverse("households:detail", kwargs={"household_id": household.pk})


def member_url(household: Any, user: Any, action: str) -> str:
    return reverse(
        f"households:{action}", kwargs={"household_id": household.pk, "user_id": user.pk}
    )


# --- Landing, list and creation ---


def test_visitors_go_to_sign_in_and_signed_in_users_to_their_households(
    client: Client, ana: Any
) -> None:
    assert client.get("/")["Location"] == reverse("accounts:login")
    client.force_login(ana)
    assert client.get("/")["Location"] == reverse("households:list")


def test_household_pages_need_a_sign_in(client: Client, two_households: tuple[Any, Any]) -> None:
    for url in (reverse("households:list"), detail(two_households[0])):
        response = client.get(url)
        assert response.status_code == 302
        assert response["Location"].startswith(reverse("accounts:login"))


def test_the_list_shows_only_my_households(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    client.force_login(ana)
    page = client.get(reverse("households:list")).content.decode()
    assert "Casa Dupont" in page
    assert "Chez Marc" not in page


def test_creating_a_household_makes_me_its_moderator(client: Client, ana: Any) -> None:
    client.force_login(ana)
    response = client.post(reverse("households:create"), {"name": "Flat 4B"})
    household = Household.objects.get(name="Flat 4B")
    assert response["Location"] == stock(household)
    assert Membership.objects.get(household=household, user=ana).role == Role.MODERATOR


def test_creating_a_household_needs_a_name(client: Client, ana: Any) -> None:
    client.force_login(ana)
    assert client.post(reverse("households:create"), {"name": "  "}).status_code == 200
    assert not Household.objects.exists()


# --- Isolation ---


def test_a_member_cannot_open_another_household_and_gets_a_404(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    client.force_login(ana)
    assert client.get(detail(two_households[0])).status_code == 200
    assert client.get(detail(two_households[1])).status_code == 404


def test_a_household_that_does_not_exist_looks_the_same_as_one_you_cannot_see(
    client: Client, ana: Any
) -> None:
    client.force_login(ana)
    missing = reverse(
        "households:detail", kwargs={"household_id": "00000000-0000-4000-8000-000000000000"}
    )
    assert client.get(missing).status_code == 404


def test_admins_can_open_any_household(
    client: Client, make_admin: Callable[..., Any], two_households: tuple[Any, Any]
) -> None:
    client.force_login(make_admin())
    assert all(client.get(detail(h)).status_code == 200 for h in two_households)


def test_a_forged_request_cannot_touch_another_households_membership(
    client: Client, ana: Any, marc: Any, two_households: tuple[Any, Any]
) -> None:
    mine, theirs = two_households
    client.force_login(ana)
    # Marc is only a member of "theirs"; Ana is a moderator of "mine" only.
    assert client.post(member_url(mine, marc, "remove")).status_code == 404
    assert client.post(member_url(theirs, marc, "remove")).status_code == 404
    assert Membership.objects.filter(household=theirs, user=marc).exists()


# --- Invitations ---


def create_link(client: Client, household: Any) -> str:
    response = client.post(reverse("households:invite", kwargs={"household_id": household.pk}))
    assert response.status_code == 200
    match = re.search(r"/join/[^\"<\s]+", response.content.decode())
    assert match is not None
    return match.group(0)


def test_a_moderator_creates_a_link_that_is_shown_once(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    client.force_login(ana)
    link = create_link(client, mine)
    assert link.startswith("/join/") or "/join/" in link
    assert "/join/" not in client.get(detail(mine)).content.decode()


def test_opening_the_invite_address_again_shows_the_household_without_a_link(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    client.force_login(ana)
    create_link(client, mine)
    response = client.get(reverse("households:invite", kwargs={"household_id": mine.pk}))
    assert response.status_code == 200
    assert "Casa Dupont" in response.content.decode()
    assert "/join/" not in response.content.decode()


def test_ordinary_members_cannot_create_invitation_links(
    client: Client, ana: Any, marc: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    services.accept_invitation(raw_token=token, user=marc)
    client.force_login(marc)
    response = client.post(reverse("households:invite", kwargs={"household_id": mine.pk}))
    assert response.status_code == 403


def test_a_new_person_signs_up_through_a_link_and_lands_in_the_household(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    join = reverse("households:join", kwargs={"token": token})
    assert "Casa Dupont" in client.get(join).content.decode()
    response = client.post(
        join,
        {
            "email": "newbie@example.org",
            "display_name": "Newbie",
            "password1": STRONG_PASSWORD,
            "password2": STRONG_PASSWORD,
        },
    )
    assert response["Location"] == stock(mine)
    assert "_auth_user_id" in client.session
    assert Membership.objects.filter(household=mine, user__email="newbie@example.org").exists()


def test_the_same_link_cannot_be_used_twice(
    client: Client, ana: Any, two_households: tuple[Any, Any], make_user: Callable[..., Any]
) -> None:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    join = reverse("households:join", kwargs={"token": token})
    client.force_login(make_user())
    assert client.post(join).status_code == 302
    second = Client()
    page = second.get(join).content.decode()
    assert "expired or was already used" in page
    assert 'name="email"' not in page


def test_signing_up_needs_matching_strong_passwords(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    join = reverse("households:join", kwargs={"token": token})
    response = client.post(
        join,
        {"email": "x@example.org", "display_name": "X", "password1": "short", "password2": "other"},
    )
    assert response.status_code == 200
    assert not Membership.objects.filter(user__email="x@example.org").exists()


def test_a_signed_in_user_can_join_with_a_link(
    client: Client, ana: Any, marc: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    client.force_login(marc)
    join = reverse("households:join", kwargs={"token": token})
    assert "Join" in client.get(join).content.decode()
    response = client.post(join)
    assert response["Location"] == stock(mine)
    assert Membership.objects.get(household=mine, user=marc).role == Role.MEMBER


def test_opening_an_invitation_as_a_member_leads_to_stock(
    client: Client, ana: Any, marc: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    client.force_login(ana)
    page = client.get(reverse("households:join", kwargs={"token": token})).content.decode()
    assert f'href="{stock(mine)}"' in page and "Open the household" in page
    assert f'href="{detail(mine)}"' not in page


def test_a_link_that_does_not_exist_shows_the_same_message(client: Client) -> None:
    page = client.get(reverse("households:join", kwargs={"token": "nonsense"})).content.decode()
    assert "expired or was already used" in page


# --- Member management ---


@pytest.fixture
def shared(ana: Any, marc: Any, two_households: tuple[Any, Any]) -> Any:
    mine, _ = two_households
    _, token = services.create_invitation(actor=ana, household=mine)
    services.accept_invitation(raw_token=token, user=marc)
    return mine


def test_a_moderator_promotes_demotes_and_removes(
    client: Client, ana: Any, marc: Any, shared: Any
) -> None:
    client.force_login(ana)
    client.post(member_url(shared, marc, "promote"))
    assert Membership.objects.get(household=shared, user=marc).role == Role.MODERATOR
    client.post(member_url(shared, marc, "demote"))
    assert Membership.objects.get(household=shared, user=marc).role == Role.MEMBER
    client.post(member_url(shared, marc, "remove"))
    assert not Membership.objects.filter(household=shared, user=marc).exists()


def test_promoting_and_demoting_need_post(client: Client, ana: Any, marc: Any, shared: Any) -> None:
    client.force_login(ana)
    assert client.get(member_url(shared, marc, "promote")).status_code == 405
    assert client.get(member_url(shared, marc, "demote")).status_code == 405


def test_removing_a_member_asks_for_confirmation_before_doing_anything(
    client: Client, ana: Any, marc: Any, shared: Any
) -> None:
    client.force_login(ana)
    page = client.get(member_url(shared, marc, "remove")).content.decode()
    assert "Marc" in page and "Casa Dupont" in page
    assert f'action="{member_url(shared, marc, "remove")}"' in page
    assert f'href="{detail(shared)}"' in page  # the way back
    assert Membership.objects.filter(household=shared, user=marc).exists()


def test_only_moderators_see_the_removal_confirmation(
    client: Client, ana: Any, marc: Any, shared: Any, two_households: tuple[Any, Any]
) -> None:
    client.force_login(marc)
    assert client.get(member_url(shared, ana, "remove")).status_code == 403
    _, theirs = two_households
    client.force_login(ana)
    assert client.get(member_url(theirs, marc, "remove")).status_code == 404


def test_leaving_asks_for_confirmation_first(client: Client, marc: Any, shared: Any) -> None:
    client.force_login(marc)
    leave = reverse("households:leave", kwargs={"household_id": shared.pk})
    page = client.get(leave).content.decode()
    assert "Casa Dupont" in page and f'action="{leave}"' in page
    assert Membership.objects.filter(household=shared, user=marc).exists()


def test_the_household_page_links_to_the_confirmation_instead_of_acting_directly(
    client: Client, ana: Any, marc: Any, shared: Any
) -> None:
    client.force_login(ana)
    page = client.get(detail(shared)).content.decode()
    assert f'href="{member_url(shared, marc, "remove")}"' in page
    assert f'action="{member_url(shared, marc, "remove")}"' not in page
    leave = reverse("households:leave", kwargs={"household_id": shared.pk})
    assert f'href="{leave}"' in page and f'action="{leave}"' not in page


def test_the_last_moderator_refusal_is_shown_to_the_user(
    client: Client, ana: Any, shared: Any
) -> None:
    client.force_login(ana)
    response = client.post(member_url(shared, ana, "demote"), follow=True)
    assert "at least one moderator" in response.content.decode()
    assert Membership.objects.get(household=shared, user=ana).role == Role.MODERATOR


def test_an_ordinary_member_cannot_use_the_member_actions(
    client: Client, ana: Any, marc: Any, shared: Any
) -> None:
    client.force_login(marc)
    assert client.post(member_url(shared, ana, "remove")).status_code == 403
    assert Membership.objects.filter(household=shared, user=ana).exists()


def test_a_member_can_leave_their_household(client: Client, marc: Any, shared: Any) -> None:
    client.force_login(marc)
    response = client.post(reverse("households:leave", kwargs={"household_id": shared.pk}))
    assert response["Location"] == reverse("households:list")
    assert not Membership.objects.filter(household=shared, user=marc).exists()


def test_the_detail_page_shows_buttons_only_to_moderators(
    client: Client, ana: Any, marc: Any, shared: Any
) -> None:
    client.force_login(ana)
    assert "Create invite link" in client.get(detail(shared)).content.decode()
    client.force_login(marc)
    assert "Create invite link" not in client.get(detail(shared)).content.decode()


def test_the_page_with_a_new_invite_link_is_never_cached(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    client.force_login(ana)
    response = client.post(reverse("households:invite", kwargs={"household_id": mine.pk}))
    assert "no-store" in response["Cache-Control"]


def test_a_new_invite_link_comes_with_copy_and_share_buttons_and_a_clear_expiry(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    client.force_login(ana)
    page = client.post(
        reverse("households:invite", kwargs={"household_id": mine.pk})
    ).content.decode()
    assert 'id="invite-link"' in page and "readonly" in page
    assert 'data-copy-target="invite-link"' in page
    assert 'data-share-target="invite-link"' in page
    assert "24 hours" in page and "once" in page


def test_every_household_in_the_list_is_one_big_link(
    client: Client, ana: Any, two_households: tuple[Any, Any]
) -> None:
    mine, _ = two_households
    client.force_login(ana)
    page = client.get(reverse("households:list")).content.decode()
    stock = reverse("inventory:stock", kwargs={"household_id": mine.pk})
    assert re.search(rf'<a class="card card-link" href="{re.escape(stock)}"', page)


def test_the_list_has_a_friendly_empty_state(client: Client, make_user: Callable[..., Any]) -> None:
    client.force_login(make_user())
    page = client.get(reverse("households:list")).content.decode()
    assert 'class="empty-state"' in page
    assert reverse("households:create") in page
