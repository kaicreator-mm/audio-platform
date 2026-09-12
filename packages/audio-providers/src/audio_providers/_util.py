from __future__ import annotations

import importlib
import importlib.metadata
import shutil
from pathlib import Path
from typing import Any


def module_status(module: str) -> tuple[bool, str | None]:
    try:
        importlib.import_module(module)
    except Exception:
        return False, None
    try:
        return True, importlib.metadata.version(module.replace("_", "-"))
    except importlib.metadata.PackageNotFoundError:
        return True, None


def binary_status(name: str) -> tuple[bool, str | None]:
    path = shutil.which(name)
    return bool(path), path


def require_source(source_uri: str | None) -> Path:
    if not source_uri:
        raise ValueError("source_uri is required")
    if source_uri.startswith("file://"):
        source_uri = source_uri[7:]
    path = Path(source_uri)
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def json_scalar(value: Any) -> object:
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    return value
