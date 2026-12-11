"""Release authorization: decide from evidence, never from agent claims.

A release is authorized only if all of these hold (SEP-09, FIT-11):
  * the evidence is schema-valid, verdict 'pass', for exactly the release commit, clean tree;
  * the evidence was produced by this Factory version;
  * the execution contract's terms are unchanged since verification (normative digest);
  * the contract is in a releasable state, and high/critical risk carries a product-owner
    'acceptance' approval.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import contract as contracts
from .common import FactoryError, canonical_json, factory_version, load_document, sha256_bytes, sha256_file
from .schemas import errors_for

DECISION_SCHEMA = "factory.release-decision/v1"


def release_check(
    evidence_path: Path,
    commit: str,
    product: Path,
    contract_path: str | None = None,
    artifacts: list[Path] | None = None,
    allow_no_contract: bool = False,
) -> dict[str, Any]:
    ev = load_document(evidence_path)
    reasons: list[str] = []
    errs = errors_for(ev, "factory.evidence/v1")
    if errs:
        raise FactoryError("evidence is invalid:\n  - " + "\n  - ".join(errs))

    if ev["subject"]["commit"] != commit:
        reasons.append(f"evidence is for commit {ev['subject']['commit']}, not {commit}")
    if ev["subject"]["dirty"]:
        reasons.append("evidence was produced from a dirty working tree")
    if ev["verdict"] != "pass":
        reasons.append(f"verification verdict is {ev['verdict']!r}")
    if ev["factory"]["version"] != factory_version():
        reasons.append(f"evidence produced by Factory {ev['factory']['version']}, release check is {factory_version()}")

    path = contract_path or (ev["contract"] or {}).get("path")
    if not path:
        if not allow_no_contract:
            reasons.append("no execution contract (use --allow-no-contract for contract-less releases)")
    else:
        doc = contracts.load_contract(product / path)
        problems = contracts.validate_contract(doc)
        reasons += [f"contract: {p}" for p in problems]
        if not problems:
            if ev["contract"] and contracts.normative_digest(doc) != ev["contract"]["digest"]:
                reasons.append("contract terms changed after verification")
            if doc["status"] not in contracts.RELEASABLE_STATES:
                reasons.append(f"contract status is {doc['status']!r}; expected delivered or accepted")
            if doc["risk"]["level"] in contracts.ACCEPTANCE_REQUIRED_RISKS and not contracts.has_approval(doc, "acceptance"):
                reasons.append(f"risk {doc['risk']['level']!r} requires a product-owner acceptance approval")

    decision = {
        "schema": DECISION_SCHEMA,
        "decision": "refused" if reasons else "authorized",
        "commit": commit,
        "reasons": reasons or ["all release conditions satisfied"],
        "evidence_digest": "sha256:" + sha256_bytes(canonical_json(ev).encode()),
        "contract": path,
        "artifacts": {str(a): "sha256:" + sha256_file(a) for a in (artifacts or [])},
    }
    errs = errors_for(decision, DECISION_SCHEMA)
    if errs:  # pragma: no cover - internal consistency
        raise FactoryError("internal: invalid decision document: " + "; ".join(errs))
    return decision
