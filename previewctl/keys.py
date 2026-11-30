"""An SSH key worked out from the Hetzner token, so no second secret has to be stored.

The public key reveals nothing about the token (it goes through SHA-256 first). Anyone who holds
the token could already delete the servers, so deriving the key from it adds no new exposure.
"""

import hashlib

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

_CONTEXT = b"kitchenhelper-preview-ssh-key\0"


def derive_keypair(token: str) -> tuple[str, str]:
    """Return (private key in OpenSSH format, public key in OpenSSH format)."""
    seed = hashlib.sha256(_CONTEXT + token.encode()).digest()
    key = Ed25519PrivateKey.from_private_bytes(seed)
    private = key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()).decode()
    public = key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()
    return private, public


def key_name(public_key: str) -> str:
    """A name for the key in Hetzner that changes if the token (and so the key) changes."""
    return f"kitchenhelper-preview-{hashlib.sha256(public_key.encode()).hexdigest()[:8]}"
