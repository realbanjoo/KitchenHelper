"""A change sent twice (a lost answer, then a replay from the phone) is applied once."""

import uuid
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from django.test import Client
from django.utils import timezone

from core.models import ProcessedRequest, purge_old_requests
from inventory.models import OwnedTool
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]
url = app_urls("inventory")


def toggle(household: Any) -> str:
    return url("tool_toggle", household, key="pan")


def test_the_same_request_id_is_applied_once(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    request_id = str(uuid.uuid4())
    body = {"kh_request_id": request_id, "owned": "1"}
    first = client.post(toggle(household), body)
    second = client.post(toggle(household), {**body, "owned": "0"})  # would undo it if it ran
    assert first.status_code == 302 and second.status_code == 303
    assert OwnedTool.objects.filter(household=household, tool=pan).exists()  # second never ran
    assert ProcessedRequest.objects.count() == 1


def test_a_new_request_id_is_a_new_change(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    client.post(toggle(household), {"kh_request_id": str(uuid.uuid4())})
    client.post(toggle(household), {"kh_request_id": str(uuid.uuid4())})
    assert not OwnedTool.objects.exists()


def test_a_replay_gets_a_plain_answer_it_can_read(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    body = {"kh_request_id": str(uuid.uuid4())}
    client.post(toggle(household), body)
    again = client.post(toggle(household), body, headers={"X-KH-Replay": "1"})
    assert again.status_code == 200 and again["X-KH-Duplicate"] == "1"


def test_a_duplicate_goes_back_to_the_page_the_phone_asked_for(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    body = {"kh_request_id": str(uuid.uuid4()), "kh_next": "/households/"}
    client.post(toggle(household), body)
    assert client.post(toggle(household), body)["Location"] == "/households/"
    evil = {**body, "kh_next": "https://evil.example/"}
    assert client.post(toggle(household), evil)["Location"] == "/"


def test_two_people_may_use_the_same_id(
    client: Client, ana: Any, marc: Any, household: Any, pan: Any
) -> None:
    request_id = str(uuid.uuid4())
    client.force_login(ana)
    client.post(toggle(household), {"kh_request_id": request_id})
    assert ProcessedRequest.objects.filter(user=ana).count() == 1
    other = Client()
    other.force_login(marc)
    assert other.post(toggle(household), {"kh_request_id": request_id}).status_code == 404
    assert ProcessedRequest.objects.filter(user=marc).count() == 0  # refused: nothing recorded


def test_a_refused_request_can_be_sent_again(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    request_id = str(uuid.uuid4())
    missing = url("tool_toggle", household, key="nope")
    assert client.post(missing, {"kh_request_id": request_id}).status_code == 404
    assert not ProcessedRequest.objects.exists()
    assert client.post(toggle(household), {"kh_request_id": request_id}).status_code == 302


def test_a_server_error_does_not_use_up_the_id(ana: Any, household: Any, pan: Any) -> None:
    client = Client(raise_request_exception=False)
    client.force_login(ana)
    request_id = str(uuid.uuid4())
    with patch("inventory.tool_views.tools.set_tool_owned", side_effect=RuntimeError("boom")):
        assert client.post(toggle(household), {"kh_request_id": request_id}).status_code == 500
    assert not ProcessedRequest.objects.exists()
    assert client.post(toggle(household), {"kh_request_id": request_id}).status_code == 302


@pytest.mark.parametrize("value", ["", "not-a-uuid", "12345"])
def test_requests_without_a_valid_id_are_not_recorded(
    client: Client, ana: Any, household: Any, pan: Any, value: str
) -> None:
    client.force_login(ana)
    assert client.post(toggle(household), {"kh_request_id": value}).status_code == 302
    assert not ProcessedRequest.objects.exists()


def test_old_records_are_removed(ana: Any) -> None:
    old = ProcessedRequest.objects.create(user=ana, request_id=uuid.uuid4())
    ProcessedRequest.objects.filter(pk=old.pk).update(
        created_at=timezone.now() - timedelta(days=15)
    )
    fresh = ProcessedRequest.objects.create(user=ana, request_id=uuid.uuid4())
    assert purge_old_requests() == 1
    assert list(ProcessedRequest.objects.all()) == [fresh]


def test_a_change_held_back_by_a_forced_password_change_is_not_recorded(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    ana.must_change_password = True
    ana.save()
    client.force_login(ana)
    request_id = str(uuid.uuid4())
    held = client.post(toggle(household), {"kh_request_id": request_id})
    assert held.status_code == 302 and "password" in held["Location"]
    assert not ProcessedRequest.objects.exists()  # the view never ran: it can still be sent
    assert not OwnedTool.objects.exists()


def test_the_worker_stores_the_request_id_it_made_up_and_refuses_odd_addresses(
    client: Client,
) -> None:
    script = client.get("/sw.js").content.decode()
    assert 'fields.set("kh_request_id"' in script
    assert '"\\\\"' in script  # a backslash in the return address is refused


def test_a_refused_change_can_be_sent_again(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    request_id = str(uuid.uuid4())
    refused = client.post(url("tool_add", household), {"kh_request_id": request_id, "name": ""})
    assert refused.status_code == 302  # a refusal also redirects
    assert ProcessedRequest.objects.count() == 0  # so it must not use the id up
    client.post(url("tool_add", household), {"kh_request_id": request_id, "name": "Mandoline"})
    assert OwnedTool.objects.filter(household=household, tool__name_en="Mandoline").exists()


def test_the_tool_form_says_which_state_it_wants(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    client.force_login(ana)
    for _ in range(2):  # the same wish sent twice leaves the same result
        client.post(toggle(household), {"owned": "1"})
        assert OwnedTool.objects.filter(household=household, tool=pan).exists()
    client.post(toggle(household), {"owned": "0"})
    assert not OwnedTool.objects.filter(household=household, tool=pan).exists()
