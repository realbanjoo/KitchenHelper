"""Gunicorn access-log lines with the secret parts of URLs hidden.

Invitation links (``/join/<token>/``) and password reset links
(``/accounts/password/reset/<uid>/<token>/``) carry a secret in the path. Gunicorn's access log
would otherwise write it in clear text, where anyone who can read the container logs could use
it. Start gunicorn with ``--logger-class core.gunicorn_logging.RedactingLogger``.
"""

import re
from typing import Any

from gunicorn.glogging import Logger

HIDDEN = "<hidden>"
_SECRET_PATHS = (
    re.compile(r"(/join/)[^/\s\"?]+"),
    re.compile(r"(/accounts/password/reset/)[^/\s\"?]+/[^/\s\"?]+"),
)
# Log fields that can contain a path: request line, path, and referer.
_PATH_FIELDS = ("r", "U", "f")


def redact(text: str) -> str:
    """Replace the secret part of any invitation or reset address in ``text``."""
    for pattern in _SECRET_PATHS:
        text = pattern.sub(rf"\1{HIDDEN}", text)
    return text


class RedactingLogger(Logger):
    """A gunicorn logger that never writes invitation or reset tokens."""

    def atoms(self, resp: Any, req: Any, environ: Any, request_time: Any) -> dict[str, Any]:
        atoms: dict[str, Any] = super().atoms(resp, req, environ, request_time)
        for field in _PATH_FIELDS:
            if field in atoms:
                atoms[field] = redact(str(atoms[field]))
        return atoms
