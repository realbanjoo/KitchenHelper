"""Run a product's resolved quality policy and produce commit-bound evidence.

Independence properties (see docs/architecture/trust-model.md):
  * the checks and their blocking status come from Factory profiles, not the candidate;
  * with a base ref, the product manifest itself is read from the base commit, so a
    candidate change to factory.yaml cannot weaken the policy it is verified against;
  * a check that cannot run is 'unavailable', never 'pass' (QLT-18);
  * evidence holds only tool output, digests and exit codes, never agent claims.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import contract as contracts
from . import sync as syncmod
from .common import (
    FACTORY_ROOT,
    FactoryError,
    factory_version,
    git,
    git_changed_files,
    git_head,
    git_is_dirty,
    git_show,
    is_null_ref,
    matches_any,
    parse_document,
    sha256_bytes,
)
from .policy import Policy, load_manifest, resolve
from .schemas import require_valid

EVIDENCE_SCHEMA = "factory.evidence/v1"
OUTPUT_TAIL_CHARS = 3000


@dataclass
class Context:
    product: Path
    policy: Policy
    policy_source: str
    base: str | None
    changed_files: list[str] | None
    contract_path: str | None
    contract: dict[str, Any] | None
    contract_errors: list[str] = field(default_factory=list)
    # The candidate's own manifest, used only to check what it vendored (never for policy).
    head_policy: Policy | None = None
    head_error: str | None = None


# ---------------------------------------------------------------- builtin checks
# Each returns (status, detail).


def _sync_integrity(ctx: Context) -> tuple[str, str]:
    """Vendored files are consistent with the candidate's manifest and this verifier.

    Uses the candidate (head) manifest on purpose: an upgrade PR legitimately changes
    factory.version, profiles and vendored files together. Whether that change was allowed
    is decided by governance.protected-paths against the base policy.
    """
    if ctx.head_policy is None:
        return "fail", f"factory.yaml of the candidate is invalid: {ctx.head_error}"
    adopted = ctx.head_policy.factory_version
    problems = syncmod.lock_drift(ctx.product, ctx.head_policy.harness_files)
    lock = syncmod.read_lock(ctx.product) if not problems else None
    if lock and lock["factory_version"] != adopted:
        problems.append(f"lock is for Factory {lock['factory_version']}, factory.yaml adopts {adopted}")
    running = factory_version()
    if adopted != running:
        problems.append(f"verifier is Factory {running}, product adopts {adopted}: align the workflow's actions/verify ref")
    scope = "lock vs disk"
    if not problems and syncmod.has_sources():
        problems.extend(syncmod.source_drift(ctx.product, ctx.head_policy))
        scope = "lock vs disk vs Factory sources"
    if problems:
        return "fail", "\n".join(problems)
    return "pass", f"vendored files match ({scope})"


def _protected_paths(ctx: Context) -> tuple[str, str]:
    if ctx.changed_files is None:
        return "unavailable", "no base ref: cannot compute the change set"
    authorized: list[str] = []
    if ctx.contract and not ctx.contract_errors and contracts.has_approval(ctx.contract, "authorization"):
        authorized = ctx.contract["scope"].get("authorized_protected_paths", [])
    touched = [f for f in ctx.changed_files if matches_any(f, ctx.policy.protected_paths)]
    violations = [f for f in touched if not matches_any(f, authorized)]
    if violations:
        return "fail", "protected paths changed without contract authorization:\n" + "\n".join(violations)
    if touched:
        return "pass", "protected paths changed with contract authorization:\n" + "\n".join(touched)
    return "pass", "no protected path changed"


def _contract_valid(ctx: Context) -> tuple[str, str]:
    if ctx.contract is None:
        return "unavailable", ctx.contract_path or "no execution contract found for this change"
    if ctx.contract_errors:
        return "fail", "\n".join(ctx.contract_errors)
    if ctx.contract["status"] not in contracts.AUTHORIZED_STATES:
        return "fail", f"contract status is {ctx.contract['status']!r}: implementation is not authorized"
    return "pass", f"{ctx.contract['id']} ({ctx.contract['status']}, risk {ctx.contract['risk']['level']})"


def _contract_scope(ctx: Context) -> tuple[str, str]:
    if ctx.contract is None or ctx.changed_files is None:
        return "unavailable", "needs both a contract and a base ref"
    allowed = ctx.contract["scope"]["paths"] + [ctx.contract_path or ""]
    outside = [f for f in ctx.changed_files if not matches_any(f, allowed)]
    if outside:
        return "fail", "changed outside the contract scope:\n" + "\n".join(outside)
    return "pass", f"{len(ctx.changed_files)} changed file(s) within scope"


BUILTINS = {
    "sync-integrity": _sync_integrity,
    "protected-paths": _protected_paths,
    "contract-valid": _contract_valid,
    "contract-scope": _contract_scope,
}


# ---------------------------------------------------------------- command checks


def _run_command(check: dict[str, Any], product: Path) -> dict[str, Any]:
    missing = [tool for tool in check.get("requires", []) if shutil.which(tool) is None]
    if missing:
        return {"status": "unavailable", "detail": f"required tool(s) not installed: {', '.join(missing)}"}
    started = time.monotonic()
    try:
        proc = subprocess.run(
            check["run"],
            shell=True,
            cwd=product,
            capture_output=True,
            text=True,
            timeout=check.get("timeout_seconds", 900),
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "detail": "timed out", "duration_seconds": round(time.monotonic() - started, 2)}
    output = proc.stdout + proc.stderr
    if proc.returncode == 0:
        status = "pass"
    elif proc.returncode == 127:
        status = "unavailable"
    else:
        status = "fail"
    return {
        "status": status,
        "exit_code": proc.returncode,
        "duration_seconds": round(time.monotonic() - started, 2),
        "output_digest": "sha256:" + sha256_bytes(output.encode()),
        "output_tail": output[-OUTPUT_TAIL_CHARS:],
    }


# ---------------------------------------------------------------- orchestration


def _resolve_policy(product: Path, base: str | None, policy_from: str) -> tuple[Policy, str]:
    if policy_from == "base" and base:
        text = git_show(product, base, "factory.yaml")
        if text is not None:
            return resolve(parse_document(text, "factory.yaml")), f"base:{base}"
    return resolve(load_manifest(product)), "worktree"


def _find_contract(
    product: Path, policy: Policy, changed: list[str] | None, requested: str | None
) -> tuple[str | None, str | None]:
    """Return (path, note). 'auto' picks the single contract file changed in this change set."""
    if requested and requested != "auto":
        return requested, None
    if changed is None:
        return None, "contract auto-detection needs a base ref"
    candidates = [f for f in changed if f.startswith(policy.contracts_dir.rstrip("/") + "/") and f.endswith((".yaml", ".yml"))]
    candidates = [f for f in candidates if (product / f).exists()]
    if len(candidates) == 1:
        return candidates[0], None
    if not candidates:
        return None, f"no contract file under {policy.contracts_dir}/ changed in this change set"
    return None, "several contract files changed; pass --contract explicitly: " + ", ".join(candidates)


def verify(
    product: Path,
    base: str | None = None,
    contract_arg: str | None = "auto",
    policy_from: str = "base",
) -> dict[str, Any]:
    product = product.resolve()
    if is_null_ref(base):
        base = None
    if base:
        base = (git(product, "rev-parse", "--verify", f"{base}^{{commit}}") or "").strip()
    changed = git_changed_files(product, base) if base else None
    policy, policy_source = _resolve_policy(product, base, policy_from)

    contract_path, note = _find_contract(product, policy, changed, contract_arg)
    contract_doc, contract_errors = None, []
    if contract_path:
        try:
            contract_doc = contracts.load_contract(product / contract_path)
            requirements = contracts.load_requirements(product / policy.requirements_path)
            contract_errors = contracts.validate_contract(contract_doc, requirements)
        except FactoryError as exc:
            contract_errors = [str(exc)]
            contract_doc = contract_doc or {}
    ctx = Context(product, policy, policy_source, base, changed, contract_path or note, contract_doc, contract_errors)
    try:
        ctx.head_policy = resolve(load_manifest(product))
    except FactoryError as exc:
        ctx.head_error = str(exc)

    required = set()
    if contract_doc and not contract_errors:
        required = set(contract_doc.get("verification", {}).get("required_checks", []))

    results = []
    for check in policy.checks:
        blocking = bool(check["blocking"]) or check["id"] in required
        entry = {
            "id": check["id"],
            "description": check["description"],
            "category": check.get("category", "other"),
            "blocking": blocking,
        }
        if "builtin" in check:
            status, detail = BUILTINS[check["builtin"]](ctx)
            entry.update(status=status, detail=detail)
        else:
            entry.update(command=check["run"], **_run_command(check, product))
        results.append(entry)
    for missing in sorted(required - {c["id"] for c in policy.checks}):
        results.append(
            {
                "id": missing,
                "blocking": True,
                "status": "error",
                "detail": "required by the contract but not defined by the quality policy",
            }
        )

    blocking = [r for r in results if r["blocking"]]
    if any(r["status"] in ("fail", "error") for r in blocking):
        verdict = "fail"
    elif any(r["status"] in ("unavailable", "skipped") for r in blocking):
        verdict = "incomplete"
    else:
        verdict = "pass"

    evidence = {
        "schema": EVIDENCE_SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "factory": {"version": factory_version(), "ref": os.environ.get("FACTORY_REF") or str(FACTORY_ROOT)},
        "subject": {
            "product": policy.product,
            "commit": git_head(product),
            "dirty": git_is_dirty(product),
            "base": base,
            "changed_files": changed if changed is not None else [],
        },
        "policy": {
            "digest": policy.digest,
            "source": policy_source,
            "profiles": [f"{p['id']}@{p['version']}" for p in policy.profiles],
            "waivers": policy.waivers,
        },
        "contract": None
        if not contract_doc
        else {
            "path": contract_path,
            "id": contract_doc.get("id", "?"),
            "status": contract_doc.get("status", "?"),
            "risk": contract_doc.get("risk", {}).get("level", "?"),
            "digest": contracts.normative_digest(contract_doc),
        },
        "checks": results,
        "verdict": verdict,
    }
    return require_valid(evidence, EVIDENCE_SCHEMA, "evidence")


STATUS_ICON = {"pass": "✅", "fail": "❌", "error": "❌", "unavailable": "⚠️", "skipped": "⚠️"}


def summary_markdown(ev: dict[str, Any]) -> str:
    """Short, phone-readable summary (QLT-20)."""
    s = ev["subject"]
    lines = [
        f"## Factory verification: **{ev['verdict'].upper()}**",
        "",
        f"- Product `{s['product']}` at `{(s['commit'] or 'no-commit')[:12]}`"
        + (" (uncommitted changes!)" if s["dirty"] else ""),
        f"- Factory {ev['factory']['version']} · policy `{ev['policy']['digest'][7:19]}` from {ev['policy']['source']}",
        f"- Profiles: {', '.join(ev['policy']['profiles'])}",
    ]
    if ev["contract"]:
        c = ev["contract"]
        lines.append(f"- Contract {c['id']} ({c['status']}, risk {c['risk']}) `{c['path']}`")
    else:
        lines.append("- Contract: none")
    for w in ev["policy"]["waivers"]:
        lines.append(f"- ⚠️ Waiver on `{w['check']}`: {w['reason']}")
    lines += ["", "| Check | Result | Gate |", "|---|---|---|"]
    for r in ev["checks"]:
        lines.append(f"| `{r['id']}` | {STATUS_ICON[r['status']]} {r['status']} | {'blocking' if r['blocking'] else 'signal'} |")
    details = [r for r in ev["checks"] if r["status"] != "pass"]
    if details:
        lines += ["", "### Findings"]
        for r in details:
            text = (r.get("detail") or r.get("output_tail") or "").strip()
            lines += ["", f"**{r['id']}** ({r['status']})", "```", text[-1500:], "```"]
    return "\n".join(lines) + "\n"
