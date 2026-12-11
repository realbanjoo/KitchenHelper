"""Execution-contract semantics beyond the JSON Schema.

The schema checks shape; this module checks meaning: authorization state, approvals,
traceability to product requirements, and which terms are normative.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .common import FactoryError, canonical_json, load_document, sha256_bytes
from .schemas import errors_for

CONTRACT_SCHEMA = "factory.execution-contract/v1"
REQUIREMENTS_SCHEMA = "factory.requirements/v1"

AUTHORIZED_STATES = {"authorized", "in-progress", "delivered", "accepted"}
RELEASABLE_STATES = {"delivered", "accepted"}
ACCEPTANCE_REQUIRED_RISKS = {"high", "critical"}
# Fields that may change after verification without invalidating evidence.
NON_NORMATIVE_FIELDS = {"status", "approvals", "checkpoints", "issue"}


def has_approval(contract: dict[str, Any], kind: str, role: str = "product-owner") -> bool:
    return any(a["kind"] == kind and a["role"] == role for a in contract.get("approvals", []))


def normative_digest(contract: dict[str, Any]) -> str:
    """Digest of the contract terms (scope, criteria, risk, ...), excluding status/approvals."""
    terms = {k: v for k, v in contract.items() if k not in NON_NORMATIVE_FIELDS}
    return "sha256:" + sha256_bytes(canonical_json(terms).encode())


def requirement_index(requirements: dict[str, Any]) -> dict[str, set[str]]:
    return {r["id"]: {ac["id"] for ac in r["acceptance_criteria"]} for r in requirements["requirements"]}


def validate_requirements(doc: Any) -> list[str]:
    errors = errors_for(doc, REQUIREMENTS_SCHEMA)
    if errors:
        return errors
    seen: set[str] = set()
    for req in doc["requirements"]:
        if req["id"] in seen:
            errors.append(f"duplicate requirement id {req['id']}")
        seen.add(req["id"])
        ac_ids = [ac["id"] for ac in req["acceptance_criteria"]]
        if len(ac_ids) != len(set(ac_ids)):
            errors.append(f"{req['id']}: duplicate acceptance criterion ids")
    return errors


def validate_contract(contract: Any, requirements: dict[str, Any] | None = None) -> list[str]:
    """Schema + semantic validation. Returns a list of errors (empty if valid)."""
    errors = errors_for(contract, CONTRACT_SCHEMA)
    if errors:
        return errors

    local_ids = [ac["id"] for ac in contract["acceptance_criteria"] if isinstance(ac, dict)]
    if len(local_ids) != len(set(local_ids)):
        errors.append("acceptance_criteria: duplicate contract-local ids")

    if contract["status"] in AUTHORIZED_STATES and not has_approval(contract, "authorization"):
        errors.append(f"status {contract['status']!r} requires a product-owner 'authorization' approval")
    if contract["status"] == "accepted" and not has_approval(contract, "acceptance"):
        errors.append("status 'accepted' requires a product-owner 'acceptance' approval")
    if contract["scope"].get("authorized_protected_paths") and not has_approval(contract, "authorization"):
        errors.append("scope.authorized_protected_paths requires a product-owner 'authorization' approval")

    req_refs = contract.get("requirements", [])
    ac_refs = [ac for ac in contract["acceptance_criteria"] if isinstance(ac, str)]
    if requirements is not None:
        index = requirement_index(requirements)
        for rid in req_refs:
            if rid not in index:
                errors.append(f"requirements: {rid} not found in requirements file")
        for ref in ac_refs:
            rid, ac = ref.split(".")
            if rid not in req_refs:
                errors.append(f"acceptance_criteria: {ref} belongs to {rid}, which is not listed in requirements")
            elif rid in index and ac not in index[rid]:
                errors.append(f"acceptance_criteria: {ref} not found in requirements file")
    return errors


def load_contract(path: Path) -> dict[str, Any]:
    doc = load_document(path)
    if not isinstance(doc, dict):
        raise FactoryError(f"{path}: contract must be a mapping")
    return doc


def load_requirements(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    doc = load_document(path)
    errs = validate_requirements(doc)
    if errs:
        raise FactoryError(f"{path} is invalid:\n  - " + "\n  - ".join(errs))
    return doc
