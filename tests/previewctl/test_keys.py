"""Tests for the SSH key that is worked out from the Hetzner token."""

import pytest
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_ssh_private_key,
)

from previewctl.keys import derive_keypair, key_name

pytestmark = pytest.mark.unit


def test_the_same_token_always_gives_the_same_public_key() -> None:
    assert derive_keypair("token-one")[1] == derive_keypair("token-one")[1]
    assert derive_keypair("token-one")[1] != derive_keypair("token-two")[1]


def test_the_private_key_matches_the_public_key_and_does_not_contain_the_token() -> None:
    private, public = derive_keypair("token-one")
    loaded = load_ssh_private_key(private.encode(), password=None)
    shown = loaded.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()
    assert shown == public
    assert public.startswith("ssh-ed25519 ")
    assert "token-one" not in private + public


def test_the_key_name_changes_with_the_key() -> None:
    first, second = derive_keypair("a")[1], derive_keypair("b")[1]
    assert key_name(first) != key_name(second)
    assert key_name(first).startswith("kitchenhelper-preview-")
