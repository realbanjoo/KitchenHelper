"""The production image only installs the runtime dependencies, so app code must not import more.

A form once imported a typing helper from a development-only package; every test passed (the dev
tools are installed there) but the image crashed on start. This test reads the source instead.
"""

import ast
import sys
import tomllib
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[1]
IMAGE_PACKAGES = [
    "kitchenhelper",
    "core",
    "accounts",
    "households",
    "catalog",
    "inventory",
    "recipes",
    "plans",
    "groceries",
    "suggestions",
    "curation",
    "backups",
]


def runtime_import_names() -> set[str]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = set()
    for requirement in project["dependencies"]:
        distribution = requirement.split(">")[0].split("=")[0].split("~")[0].split("<")[0].strip()
        names.add(distribution.lower().replace("-", "_"))
    return names


def imports_at_runtime(tree: ast.AST) -> list[str]:
    """Top-level module names imported outside ``if TYPE_CHECKING:`` blocks."""
    found: list[str] = []

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.If) and "TYPE_CHECKING" in ast.unparse(child.test):
                for other in child.orelse:
                    visit(ast.Module(body=[other], type_ignores=[]))
                continue
            if isinstance(child, ast.Import):
                found.extend(alias.name.split(".")[0] for alias in child.names)
            elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module:
                found.append(child.module.split(".")[0])
            visit(child)

    visit(tree)
    return found


def test_app_code_only_imports_the_standard_library_the_app_itself_and_runtime_dependencies() -> (
    None
):
    allowed = set(sys.stdlib_module_names) | set(IMAGE_PACKAGES) | runtime_import_names()
    problems = []
    for package in IMAGE_PACKAGES:
        for path in sorted((ROOT / package).rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for name in imports_at_runtime(tree):
                if name not in allowed:
                    problems.append(f"{path.relative_to(ROOT)} imports {name}")
    assert problems == []


def test_the_scanner_ignores_type_checking_imports_and_finds_real_ones() -> None:
    tree = ast.parse(
        "import os\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from dev_only import Thing\n"
        "import dev_only_two\n"
    )
    assert imports_at_runtime(tree) == ["os", "typing", "dev_only_two"]
