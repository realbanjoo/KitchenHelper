"""Profile composition: product manifest + ordered profiles -> resolved policy.

Composition rules (deliberately simple, see ADR-0008):
  1. Profiles are applied in the order listed in factory.yaml.
  2. A profile's `requires` must appear earlier in that list.
  3. Capabilities and protected paths are unioned (order preserved).
  4. Checks are merged by ID; a later profile replaces an earlier check entirely.
  5. Manifest `capabilities.add/remove` and `quality.overrides` are applied last.
     Every override is recorded as a waiver with its mandatory reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .common import FACTORY_ROOT, FactoryError, canonical_json, load_document, sha256_bytes
from .schemas import require_valid

MANIFEST_SCHEMA = "factory.manifest/v1"
PROFILE_SCHEMA = "factory.profile/v1"
RUNTIME_CAPABILITY = "factory.runtime.cli"


@dataclass
class Policy:
    product: str
    factory_version: str
    harness: str
    profiles: list[dict[str, Any]]
    capabilities: list[str]
    checks: list[dict[str, Any]]
    protected_paths: list[str]
    waivers: list[dict[str, Any]] = field(default_factory=list)
    requirements_path: str = "docs/requirements/requirements.yaml"
    contracts_dir: str = "contracts"
    harness_files: str = "committed"

    @property
    def digest(self) -> str:
        normative = {
            "profiles": [f"{p['id']}@{p['version']}" for p in self.profiles],
            "capabilities": self.capabilities,
            "checks": self.checks,
            "protected_paths": self.protected_paths,
        }
        return "sha256:" + sha256_bytes(canonical_json(normative).encode())

    def check(self, check_id: str) -> dict[str, Any] | None:
        return next((c for c in self.checks if c["id"] == check_id), None)


def load_profile(profile_id: str, root: Path = FACTORY_ROOT) -> dict[str, Any]:
    path = root / "profiles" / f"{profile_id}.yaml"
    if not path.exists():
        raise FactoryError(f"unknown profile {profile_id!r} (no {path.relative_to(root)})")
    doc = require_valid(load_document(path), PROFILE_SCHEMA, str(path))
    if doc["id"] != profile_id:
        raise FactoryError(f"{path}: id {doc['id']!r} does not match file name")
    return doc


def _union(target: list[str], items: list[str]) -> None:
    for item in items:
        if item not in target:
            target.append(item)


def resolve(manifest: dict[str, Any], root: Path = FACTORY_ROOT) -> Policy:
    require_valid(manifest, MANIFEST_SCHEMA, "factory.yaml")
    profiles, capabilities, protected = [], [RUNTIME_CAPABILITY], []
    checks: dict[str, dict[str, Any]] = {}
    seen: list[str] = []

    for pid in manifest["profiles"]:
        prof = load_profile(pid, root)
        missing = [r for r in prof.get("requires", []) if r not in seen]
        if missing:
            raise FactoryError(f"profile {pid!r} requires {missing} to be listed before it")
        seen.append(pid)
        profiles.append({"id": pid, "version": prof["version"]})
        _union(capabilities, prof.get("capabilities", []))
        _union(protected, prof.get("governance", {}).get("protected_paths", []))
        for chk in prof.get("checks", []):
            checks[chk["id"]] = {**chk, "profile": pid}

    caps_cfg = manifest.get("capabilities", {})
    _union(capabilities, caps_cfg.get("add", []))
    removed = set(caps_cfg.get("remove", []))
    if RUNTIME_CAPABILITY in removed:
        raise FactoryError(f"{RUNTIME_CAPABILITY} is mandatory and cannot be removed")
    capabilities = [c for c in capabilities if c not in removed]
    _union(protected, manifest.get("governance", {}).get("protected_paths", []))

    waivers = []
    for ov in manifest.get("quality", {}).get("overrides", []):
        cid = ov["check"]
        if cid not in checks:
            raise FactoryError(f"quality override targets unknown check {cid!r}")
        changes = {k: v for k, v in ov.items() if k not in ("check", "reason")}
        if not changes:
            raise FactoryError(f"quality override for {cid!r} changes nothing")
        checks[cid] = {**checks[cid], **changes}
        waivers.append({"check": cid, "changes": changes, "reason": ov["reason"]})

    active = [c for c in checks.values() if not c.get("disabled")]
    return Policy(
        product=manifest["product"]["name"],
        factory_version=manifest["factory"]["version"],
        harness=manifest["factory"].get("harness", "claude"),
        profiles=profiles,
        capabilities=capabilities,
        checks=active,
        protected_paths=protected,
        waivers=waivers,
        requirements_path=manifest.get("requirements", "docs/requirements/requirements.yaml"),
        contracts_dir=manifest.get("contracts_dir", "contracts"),
        harness_files=manifest["factory"].get("harness_files", "committed"),
    )


def load_manifest(product: Path) -> dict[str, Any]:
    return require_valid(load_document(product / "factory.yaml"), MANIFEST_SCHEMA, "factory.yaml")
