"""`factory init`: create a new product repository from templates/product."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from .common import FACTORY_ROOT, FactoryError, factory_version, iter_files
from .sync import sync

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def init(dest: Path, name: str, factory_repo: str, root: Path = FACTORY_ROOT) -> dict[str, Any]:
    if not NAME_RE.match(name):
        raise FactoryError("product name must match ^[a-z0-9][a-z0-9-]*$")
    if dest.exists() and any(dest.iterdir()):
        raise FactoryError(f"{dest} exists and is not empty")
    values = {
        "@@PRODUCT_NAME@@": name,
        "@@FACTORY_REPO@@": factory_repo,
        "@@FACTORY_VERSION@@": factory_version(root),
    }
    template = root / "templates" / "product"
    for src in iter_files(template):
        rel = src.relative_to(template)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = src.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copyfile(src, target)
            continue
        for key, value in values.items():
            text = text.replace(key, value)
        target.write_text(text, encoding="utf-8")
    return sync(dest, root)
