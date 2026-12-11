"""Shared helpers: Factory root discovery, file I/O, digests, globbing and git access.

This module has no knowledge of Factory concepts (profiles, contracts, ...); it only
provides small, dependency-free utilities the other modules build on.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

# tools/factory_cli/common.py -> parents[2] is the Factory root (or `.factory/runtime`
# inside a product, where the runtime subset is vendored with the same layout).
FACTORY_ROOT = Path(__file__).resolve().parents[2]

IGNORED_NAMES = {"__pycache__", ".DS_Store"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


class FactoryError(Exception):
    """A user-facing error: reported without a traceback, exit code 2."""


def factory_version(root: Path = FACTORY_ROOT) -> str:
    return (root / "VERSION").read_text(encoding="utf-8").strip()


def load_document(path: Path) -> Any:
    """Load a YAML or JSON document."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FactoryError(f"file not found: {path}") from exc
    return parse_document(text, str(path))


def parse_document(text: str, name: str = "<string>") -> Any:
    try:
        if name.endswith(".json"):
            return json.loads(text)
        return yaml.safe_load(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise FactoryError(f"cannot parse {name}: {exc}") from exc


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_files(path: Path) -> list[Path]:
    """Files under `path` (or `path` itself), sorted, skipping caches."""
    if path.is_file():
        return [path]
    out = []
    for p in sorted(path.rglob("*")):
        if not p.is_file():
            continue
        if any(part in IGNORED_NAMES for part in p.parts) or p.suffix in IGNORED_SUFFIXES:
            continue
        out.append(p)
    return out


@lru_cache(maxsize=512)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    """Translate a root-relative glob: `**` crosses directories, `*` and `?` do not."""
    i, out = 0, []
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def glob_match(path: str, pattern: str) -> bool:
    pattern = pattern.lstrip("/")
    return bool(_glob_regex(pattern).match(path))


def matches_any(path: str, patterns: list[str]) -> bool:
    return any(glob_match(path, p) for p in patterns)


# --------------------------------------------------------------------------- git


def git(repo: Path, *args: str, check: bool = True) -> str | None:
    """Run git in `repo`; return stdout, or None if git fails and check is False."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:  # git not installed
        if check:
            raise FactoryError("git is not installed") from exc
        return None
    if proc.returncode != 0:
        if check:
            raise FactoryError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return None
    return proc.stdout


def git_head(repo: Path) -> str | None:
    out = git(repo, "rev-parse", "HEAD", check=False)
    return out.strip() if out else None


def git_is_dirty(repo: Path) -> bool:
    out = git(repo, "status", "--porcelain", check=False)
    return bool(out and out.strip())


def git_changed_files(repo: Path, base: str) -> list[str]:
    out = git(repo, "diff", "--name-only", f"{base}...HEAD")
    return sorted(line for line in (out or "").splitlines() if line)


def git_show(repo: Path, rev: str, path: str) -> str | None:
    return git(repo, "show", f"{rev}:{path}", check=False)


def is_null_ref(ref: str | None) -> bool:
    return not ref or set(ref) == {"0"}
