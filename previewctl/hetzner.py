"""A minimal Hetzner Cloud API client (servers and SSH keys only)."""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from previewctl.planning import LABEL_KEY, LABEL_VALUE, LAYOUT_LABEL, LAYOUT_VERSION, Candidate

API = "https://api.hetzner.cloud/v1"
IMAGE = "docker-ce"  # Ubuntu with Docker and Compose already installed
REQUEST_TIMEOUT_SECONDS = 30

Request = Callable[[str, str, dict[str, Any] | None], dict[str, Any]]


class HetznerError(Exception):
    """A Hetzner API call failed. The message never contains the token."""

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


def urllib_request(token: str) -> Request:
    def call(method: str, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(  # noqa: S310  # fixed https URL
            API + path,
            data=data,
            method=method,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:  # noqa: S310  # nosec B310
                raw = response.read()
        except urllib.error.HTTPError as exc:
            code, message = _error_details(exc)
            raise HetznerError(
                f"Hetzner API {method} {path.split('?')[0]} failed (HTTP {exc.code}): {message}",
                code,
            ) from None
        except urllib.error.URLError as exc:
            raise HetznerError(f"Could not reach Hetzner: {exc.reason}") from None
        return dict(json.loads(raw)) if raw else {}

    return call


def _error_details(exc: urllib.error.HTTPError) -> tuple[str, str]:
    try:
        error = json.loads(exc.read())["error"]
        return str(error.get("code", "")), str(error.get("message", ""))
    except (ValueError, KeyError, TypeError):
        return "", exc.reason if isinstance(exc.reason, str) else ""


class Hetzner:
    def __init__(self, request: Request) -> None:
        self._request = request

    def servers(self) -> list[dict[str, Any]]:
        selector = urllib.parse.quote(f"{LABEL_KEY}={LABEL_VALUE}")
        reply = self._request("GET", f"/servers?label_selector={selector}&per_page=50", None)
        return list(reply["servers"])

    def server_types(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/server_types?per_page=50", None)["server_types"])

    def ensure_ssh_key(self, name: str, public_key: str) -> str:
        """Return the name of a Hetzner SSH key holding ``public_key``, uploading it if needed."""
        wanted = public_key.split()[:2]
        for key in self._request("GET", "/ssh_keys?per_page=50", None)["ssh_keys"]:
            if key["public_key"].split()[:2] == wanted:
                return str(key["name"])
        body = {"name": name, "public_key": public_key, "labels": {LABEL_KEY: LABEL_VALUE}}
        self._request("POST", "/ssh_keys", body)
        return name

    def create_server(
        self, *, name: str, candidate: Candidate, ssh_key: str, user_data: str
    ) -> dict[str, Any]:
        body = {
            "name": name,
            "server_type": candidate.server_type,
            "location": candidate.location,
            "image": IMAGE,
            "ssh_keys": [ssh_key],
            "user_data": user_data,
            "labels": {LABEL_KEY: LABEL_VALUE, LAYOUT_LABEL: LAYOUT_VERSION},
            "start_after_create": True,
        }
        return dict(self._request("POST", "/servers", body)["server"])

    def delete_server(self, server_id: int) -> None:
        self._request("DELETE", f"/servers/{server_id}", None)

    def set_labels(self, server_id: int, labels: dict[str, str]) -> None:
        self._request("PUT", f"/servers/{server_id}", {"labels": labels})
