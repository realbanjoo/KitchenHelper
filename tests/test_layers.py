"""The apps form layers. A domain module may import its own app and the layers below it.

Pages (views, urls, admin) put several apps together, so they may import any app. Imports inside
``if TYPE_CHECKING:`` do not count: they never run.
"""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[1]
LAYERS = [
    "core",
    "accounts",
    "households",
    "catalog",
    "inventory",
    "recipes",
    "plans",
    "suggestions",
    "groceries",
    "curation",
]
PAGE_MODULES = ("views.py", "_views.py", "urls.py", "admin.py")
OPTIONAL_APPS = {"backups"}  # operations code: nothing imports it, it imports anything


def runtime_imports(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.If) and "TYPE_CHECKING" in ast.unparse(child.test):
                continue
            if isinstance(child, ast.Import):
                found.extend((child.lineno, alias.name) for alias in child.names)
            elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module:
                found.append((child.lineno, child.module))
            visit(child)

    visit(tree)
    return found


def upward_imports() -> list[str]:
    problems = []
    for rank, app in enumerate(LAYERS):
        folder = ROOT / app
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*.py")):
            if "migrations" in path.parts or path.name.endswith(PAGE_MODULES):
                continue
            for line, module in runtime_imports(ast.parse(path.read_text(encoding="utf-8"))):
                top = module.split(".")[0]
                if top in LAYERS and LAYERS.index(top) > rank:
                    problems.append(f"{path.relative_to(ROOT)}:{line} imports {module}")
    return problems


def test_no_domain_module_imports_a_higher_layer() -> None:
    assert upward_imports() == []


def test_every_app_in_the_image_has_a_layer() -> None:
    apps = {p.parent.name for p in ROOT.glob("*/apps.py")}
    assert apps - set(LAYERS) - OPTIONAL_APPS - {"kitchenhelper"} == set()
