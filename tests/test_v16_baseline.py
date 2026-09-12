"""Guard the v1.6 standalone/audio-capability development baseline."""

from __future__ import annotations

import ast
from pathlib import Path

from adapters.runtime.settings import RuntimeSettings
from audio_providers import default_registry

ROOT = Path(__file__).resolve().parents[1]


def test_v16_current_docs_and_packages_exist() -> None:
    required = (
        "docs/product/PRD-v1.6.0.md",
        "docs/implementation/v1.6/STATUS.md",
        "docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md",
        "docs/implementation/v1.6/LOCAL_TASK_PACK.md",
        "packages/audio-providers/pyproject.toml",
        "packages/audio-production/pyproject.toml",
    )
    assert not [path for path in required if not (ROOT / path).is_file()]


def test_standard_runtime_defaults_to_sqlite_without_redis_contract(monkeypatch) -> None:
    for name in list(__import__("os").environ):
        if name.startswith("AUDIO_PLATFORM_"):
            monkeypatch.delenv(name, raising=False)
    settings = RuntimeSettings.from_env()
    assert settings.database_url.startswith("sqlite:///")
    assert not hasattr(settings, "redis_url")
    assert not hasattr(settings, "job_mode")


def test_production_python_does_not_import_redis_or_rq() -> None:
    offenders: list[str] = []
    for root_name in ("apps", "packages", "verticals", "tools"):
        for path in (ROOT / root_name).rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".", 1)[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [(node.module or "").split(".", 1)[0]]
                else:
                    continue
                if any(name in {"redis", "rq"} for name in names):
                    offenders.append(path.relative_to(ROOT).as_posix())
    assert not offenders, offenders


def test_lock_and_workspace_metadata_do_not_require_redis_or_rq() -> None:
    root_pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert '"audio-providers"' in root_pyproject
    assert '"audio-production"' in root_pyproject
    assert '\nname = "redis"\n' not in lock
    assert '\nname = "rq"\n' not in lock
    assert "browser = [" in lock
    package_json = (ROOT / "apps/ops-web/package.json").read_text(encoding="utf-8")
    assert '"@playwright/test"' not in package_json


def test_default_capability_registry_has_baseline_and_model_boundaries() -> None:
    ids = {item.capability_id for item in default_registry().list()}
    assert {"media.probe", "audio.loudness.ebur128", "audio.transform.ffmpeg"} <= ids
    assert "audio.separation.demucs" in ids
    assert "audio.analysis.essentia" in ids
