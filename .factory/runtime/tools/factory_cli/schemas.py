"""JSON Schema validation for every Factory document.

Documents self-identify with a `schema` field such as `factory.execution-contract/v1`;
the matching schema lives in `contracts/schemas/<kind>.v<major>.schema.json`.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from .common import FACTORY_ROOT, FactoryError

SCHEMA_DIR = FACTORY_ROOT / "contracts" / "schemas"


def schema_path(schema_id: str) -> Path:
    try:
        name, version = schema_id.split("/")
        kind = name.removeprefix("factory.")
    except ValueError as exc:
        raise FactoryError(f"malformed schema id: {schema_id!r}") from exc
    return SCHEMA_DIR / f"{kind}.{version}.schema.json"


@cache
def validator(schema_id: str) -> Draft202012Validator:
    path = schema_path(schema_id)
    if not path.exists():
        raise FactoryError(f"unknown document schema: {schema_id!r}")
    schema = json.loads(path.read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def errors_for(doc: Any, expected: str | None = None) -> list[str]:
    """Return human-readable validation errors (empty list if valid)."""
    if not isinstance(doc, dict):
        return ["document must be a mapping"]
    schema_id = doc.get("schema")
    if not isinstance(schema_id, str):
        return ["missing 'schema' field (e.g. 'factory.execution-contract/v1')"]
    if expected and schema_id != expected:
        return [f"expected schema {expected!r}, found {schema_id!r}"]
    errors = []
    for err in sorted(validator(schema_id).iter_errors(doc), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in err.absolute_path) or "<root>"
        errors.append(f"{where}: {err.message}")
    return errors


def require_valid(doc: Any, expected: str, name: str) -> dict:
    errs = errors_for(doc, expected)
    if errs:
        raise FactoryError(f"{name} is invalid:\n  - " + "\n  - ".join(errs))
    return doc
