"""Vendor selected Factory capabilities into a product repository.

Invariants:
  * sync only writes or deletes files recorded in (or about to be recorded in) the
    product's `.factory/lock.json`; it refuses to overwrite unmanaged files;
  * the lock records the Factory version, the ECC commit and a sha256 per file;
  * `plan()` is pure: same Factory checkout + same manifest => same file set.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .common import FACTORY_ROOT, FactoryError, factory_version, iter_files, load_document, sha256_file, write_json
from .policy import Policy, resolve
from .schemas import errors_for, require_valid

LOCK_PATH = ".factory/lock.json"
LOCK_SCHEMA = "factory.sync-lock/v1"
CATALOG_PATH = "capabilities/catalog.yaml"
LOCAL_PREFIXES = (".claude/",)

# Harness adapters: where each capability kind lands in a product. Only Claude Code is
# implemented; another agent harness would add an entry here (see ADR-0003).
HARNESS_TARGETS = {
    "claude": {
        "skill": ".claude/skills/{name}",
        "agent": ".claude/agents/{name}",
        "command": ".claude/commands/{name}",
        "rule": ".claude/rules/factory/{name}",
        "runtime": ".factory/runtime/{path}",
    }
}


@dataclass(frozen=True)
class PlannedFile:
    target: str  # product-relative path
    source: Path  # absolute path in the Factory checkout
    capability: str


def load_catalog(root: Path = FACTORY_ROOT) -> dict[str, dict[str, Any]]:
    doc = require_valid(load_document(root / CATALOG_PATH), "factory.capability-catalog/v1", CATALOG_PATH)
    catalog: dict[str, dict[str, Any]] = {}
    for entry in doc["capabilities"]:
        if entry["id"] in catalog:
            raise FactoryError(f"duplicate capability id {entry['id']}")
        if entry["id"].split(".")[1] != entry["kind"]:
            raise FactoryError(f"capability {entry['id']}: id does not match kind {entry['kind']!r}")
        catalog[entry["id"]] = entry
    return catalog


def ecc_commit(root: Path = FACTORY_ROOT) -> str:
    lock = load_document(root / "ecc.lock")
    return lock["upstream"]["commit"]


def plan(policy: Policy, root: Path = FACTORY_ROOT) -> list[PlannedFile]:
    catalog = load_catalog(root)
    targets = HARNESS_TARGETS.get(policy.harness)
    if targets is None:
        raise FactoryError(f"unsupported harness {policy.harness!r}")
    planned: dict[str, PlannedFile] = {}
    for cap_id in policy.capabilities:
        entry = catalog.get(cap_id)
        if entry is None:
            raise FactoryError(f"unknown capability {cap_id!r} (not in {CATALOG_PATH})")
        sources = entry["source"] if isinstance(entry["source"], list) else [entry["source"]]
        for src_rel in sources:
            src = root / src_rel
            if not src.exists():
                raise FactoryError(f"capability {cap_id}: source {src_rel} does not exist")
            for f in iter_files(src):
                if entry["kind"] == "runtime":
                    target = targets["runtime"].format(path=f.relative_to(root).as_posix())
                elif entry["kind"] == "skill":
                    rel = f.relative_to(src).as_posix()
                    target = targets["skill"].format(name=src.name) + "/" + rel
                else:
                    target = targets[entry["kind"]].format(name=f.name)
                if target in planned and planned[target].source != f:
                    raise FactoryError(f"{target}: provided by both {planned[target].capability} and {cap_id}")
                planned[target] = PlannedFile(target, f, cap_id)
    return [planned[k] for k in sorted(planned)]


def read_lock(product: Path) -> dict[str, Any] | None:
    path = product / LOCK_PATH
    if not path.exists():
        return None
    return require_valid(load_document(path), LOCK_SCHEMA, LOCK_PATH)


def build_lock(policy: Policy, files: list[PlannedFile], root: Path = FACTORY_ROOT) -> dict[str, Any]:
    return {
        "schema": LOCK_SCHEMA,
        "factory_version": factory_version(root),
        "ecc_commit": ecc_commit(root),
        "harness": policy.harness,
        "capabilities": policy.capabilities,
        "files": {pf.target: sha256_file(pf.source) for pf in files},
    }


def _check_version(policy: Policy, root: Path) -> None:
    running = factory_version(root)
    if policy.factory_version != running:
        raise FactoryError(
            f"product adopts Factory {policy.factory_version} but this Factory checkout is {running}; "
            f"check out tag v{policy.factory_version}, or change factory.version explicitly to upgrade"
        )


def sync(product: Path, root: Path = FACTORY_ROOT) -> dict[str, Any]:
    """Write planned files into the product and (re)write the lock. Returns a change report."""
    from .policy import load_manifest

    policy = resolve(load_manifest(product), root)
    _check_version(policy, root)
    files = plan(policy, root)
    old = read_lock(product) or {"files": {}}
    new_lock = build_lock(policy, files, root)

    # Refuse to clobber files the Factory does not own.
    for pf in files:
        dest = product / pf.target
        if dest.exists() and pf.target not in old["files"] and sha256_file(dest) != new_lock["files"][pf.target]:
            raise FactoryError(f"refusing to overwrite unmanaged file {pf.target}")

    report = {"added": [], "updated": [], "removed": [], "unchanged": []}
    for pf in files:
        dest = product / pf.target
        digest = new_lock["files"][pf.target]
        if dest.exists() and sha256_file(dest) == digest:
            report["unchanged"].append(pf.target)
            continue
        report["updated" if dest.exists() else "added"].append(pf.target)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pf.source, dest)
        if os.access(pf.source, os.X_OK):
            dest.chmod(0o755)
    for stale in sorted(set(old["files"]) - set(new_lock["files"])):
        path = product / stale
        if path.exists():
            path.unlink()
            _prune_empty_dirs(path.parent, product)
        report["removed"].append(stale)
    write_json(product / LOCK_PATH, new_lock)
    if policy.harness_files == "local":
        _ensure_gitignored(product, LOCAL_PREFIXES)
    return report


def _ensure_gitignored(product: Path, prefixes: tuple[str, ...]) -> None:
    ignore = product / ".gitignore"
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.exists() else []
    missing = [p for p in prefixes if p not in lines and p.rstrip("/") not in lines]
    if missing:
        header = ["", "# Generated by `factory sync` (factory.harness_files: local); never commit"]
        ignore.write_text("\n".join([*lines, *header, *missing]) + "\n", encoding="utf-8")


def _prune_empty_dirs(directory: Path, stop: Path) -> None:
    while directory != stop and directory.exists() and not any(directory.iterdir()):
        directory.rmdir()
        directory = directory.parent


def lock_drift(product: Path, harness_files: str = "committed") -> list[str]:
    """Differences between the lock and the files on disk (no Factory sources needed).

    With harness_files="local", harness files (.claude/**) are generated, not committed:
    a missing one is not drift, a modified one still is.
    """
    path = product / LOCK_PATH
    if not path.exists():
        return [f"{LOCK_PATH} is missing (run `factory sync`)"]
    lock = load_document(path)
    errs = errors_for(lock, LOCK_SCHEMA)
    if errs:
        return [f"{LOCK_PATH}: {e}" for e in errs]
    problems = []
    for rel, digest in lock["files"].items():
        f = product / rel
        if not f.exists():
            if not (harness_files == "local" and rel.startswith(LOCAL_PREFIXES)):
                problems.append(f"missing: {rel}")
        elif sha256_file(f) != digest:
            problems.append(f"modified: {rel}")
    return problems


def source_drift(product: Path, policy: Policy, root: Path = FACTORY_ROOT) -> list[str]:
    """Differences between the lock and what this Factory checkout would vendor."""
    lock = read_lock(product)
    if lock is None:
        return [f"{LOCK_PATH} is missing"]
    expected = build_lock(policy, plan(policy, root), root)
    problems = []
    for key in ("factory_version", "ecc_commit", "harness", "capabilities"):
        if lock[key] != expected[key]:
            problems.append(f"lock {key} is {lock[key]!r}, expected {expected[key]!r}")
    for rel in sorted(set(lock["files"]) | set(expected["files"])):
        if rel not in expected["files"]:
            problems.append(f"not provided by this Factory version: {rel}")
        elif rel not in lock["files"]:
            problems.append(f"not yet vendored: {rel}")
        elif lock["files"][rel] != expected["files"][rel]:
            problems.append(f"differs from Factory source: {rel}")
    return problems


def has_sources(root: Path = FACTORY_ROOT) -> bool:
    """False inside a product's vendored runtime, which carries no capability sources."""
    return (root / CATALOG_PATH).exists()
