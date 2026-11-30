"""Tests for the small Hetzner API client."""

import io
import json
import urllib.error
from typing import Any

import pytest

from previewctl.hetzner import Hetzner, HetznerError, urllib_request
from previewctl.planning import Candidate

pytestmark = pytest.mark.unit


class Recorder:
    """Stands in for the HTTP layer and records every call."""

    def __init__(self, replies: dict[tuple[str, str], dict[str, Any]]) -> None:
        self.replies = replies
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def __call__(self, method: str, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        self.calls.append((method, path, body))
        return self.replies.get((method, path.split("?")[0]), {})


def test_servers_are_looked_up_by_label() -> None:
    http = Recorder({("GET", "/servers"): {"servers": [{"id": 1}]}})
    assert Hetzner(http).servers() == [{"id": 1}]
    assert "label_selector=kitchenhelper-preview%3Dyes" in http.calls[0][1]


def test_an_existing_ssh_key_is_reused_by_its_content() -> None:
    http = Recorder(
        {("GET", "/ssh_keys"): {"ssh_keys": [{"name": "mine", "public_key": "ssh-ed25519 AAA me"}]}}
    )
    assert Hetzner(http).ensure_ssh_key("new-name", "ssh-ed25519 AAA other") == "mine"
    assert [call[0] for call in http.calls] == ["GET"]


def test_a_missing_ssh_key_is_uploaded() -> None:
    http = Recorder({("GET", "/ssh_keys"): {"ssh_keys": []}})
    assert Hetzner(http).ensure_ssh_key("kh-1", "ssh-ed25519 AAA") == "kh-1"
    method, path, body = http.calls[1]
    assert (method, path) == ("POST", "/ssh_keys")
    assert body is not None and body["public_key"] == "ssh-ed25519 AAA"


def test_a_server_is_created_with_the_label_the_key_and_the_start_script() -> None:
    http = Recorder({("POST", "/servers"): {"server": {"id": 7}}})
    created = Hetzner(http).create_server(
        name="kh-preview",
        candidate=Candidate("cx-test", "fsn1", 4.0),
        ssh_key="kh-1",
        user_data="#cloud-config\n",
    )
    assert created == {"id": 7}
    body = http.calls[0][2]
    assert body is not None
    assert body["server_type"] == "cx-test"
    assert body["location"] == "fsn1"
    assert body["image"] == "docker-ce"
    assert body["ssh_keys"] == ["kh-1"]
    assert body["labels"] == {"kitchenhelper-preview": "yes", "layout": "2"}
    assert body["start_after_create"] is True


def test_deleting_and_relabelling_use_the_server_address() -> None:
    http = Recorder({})
    client = Hetzner(http)
    client.delete_server(5)
    client.set_labels(5, {"a": "b"})
    assert http.calls == [
        ("DELETE", "/servers/5", None),
        ("PUT", "/servers/5", {"labels": {"a": "b"}}),
    ]


class FakeResponse(io.BytesIO):
    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_the_http_layer_sends_the_token_in_a_header_only(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float) -> FakeResponse:
        seen["url"] = request.full_url
        seen["headers"] = dict(request.header_items())
        seen["data"] = request.data
        return FakeResponse(b'{"ok": true}')

    monkeypatch.setattr("previewctl.hetzner.urllib.request.urlopen", fake_urlopen)
    reply = urllib_request("secret-token")("POST", "/servers", {"name": "x"})
    assert reply == {"ok": True}
    assert seen["url"] == "https://api.hetzner.cloud/v1/servers"
    assert seen["headers"]["Authorization"] == "Bearer secret-token"
    assert "secret-token" not in seen["url"]
    assert json.loads(seen["data"]) == {"name": "x"}


def test_an_empty_reply_is_an_empty_object(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "previewctl.hetzner.urllib.request.urlopen", lambda request, timeout: FakeResponse(b"")
    )
    assert urllib_request("t")("DELETE", "/servers/1", None) == {}


def test_api_errors_carry_the_code_and_never_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(request: Any, timeout: float) -> FakeResponse:
        body = io.BytesIO(b'{"error": {"code": "resource_unavailable", "message": "sold out"}}')
        raise urllib.error.HTTPError(request.full_url, 412, "x", {}, body)  # type: ignore[arg-type]

    monkeypatch.setattr("previewctl.hetzner.urllib.request.urlopen", failing)
    with pytest.raises(HetznerError) as error:
        urllib_request("secret-token")("POST", "/servers", {})
    assert error.value.code == "resource_unavailable"
    assert "sold out" in str(error.value)
    assert "secret-token" not in str(error.value)


def test_network_failures_are_reported_as_hetzner_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(request: Any, timeout: float) -> FakeResponse:
        raise urllib.error.URLError("no route")

    monkeypatch.setattr("previewctl.hetzner.urllib.request.urlopen", down)
    with pytest.raises(HetznerError, match="reach Hetzner"):
        urllib_request("t")("GET", "/servers", None)
