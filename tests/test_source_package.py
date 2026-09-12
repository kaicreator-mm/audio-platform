"""Source/review package smoke gate (P0-01 / PRD-v1.5.0 CLOSURE-04).

The v1.4.1 upload shipped ``.env/.venv/.git`` and runtime artifacts inside the
review package, which proves that "trust the ignore files" is not a delivery
guarantee. Review packages are therefore built from an allowlist (``git
archive`` of HEAD, or an explicit ``git ls-files`` manifest for reviewed
uncommitted changes) and must pass a forbidden-path gate afterwards.

Policy: ``docs/development/SOURCE-PACKAGE-POLICY.md``.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "source_package.py"

REQUIRED_IN_PACKAGE = (
    "README.md",
    "AGENTS.md",
    "uv.lock",
)


def _load_script():
    spec = importlib.util.spec_from_file_location("source_package", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


source_package = _load_script()


def _tracked_files() -> set[str]:
    raw = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    return {path.replace("\\", "/") for path in raw.decode("utf-8").split("\0") if path}


def _build(source: str, tmp_path: Path) -> list[str]:
    output = tmp_path / "audio-platform-review.zip"
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--source", source, "--output", str(output)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    with zipfile.ZipFile(output) as bundle:
        return bundle.namelist()


def test_head_review_package_has_no_forbidden_paths(tmp_path: Path) -> None:
    names = _build("head", tmp_path)
    assert source_package.forbidden_paths(names) == []
    for required in REQUIRED_IN_PACKAGE:
        assert required in names


def test_head_review_package_keeps_tracked_runtime_source(tmp_path: Path) -> None:
    # "runtime" is only forbidden as the root runtime-artifact dir; the tracked
    # packages/adapters/src/adapters/runtime/ package is legitimate source and
    # must never be excluded by an over-broad pattern.
    names = _build("head", tmp_path)
    for member in (
        "packages/adapters/src/adapters/runtime/__init__.py",
        "packages/adapters/src/adapters/runtime/health.py",
        "packages/adapters/src/adapters/runtime/settings.py",
    ):
        assert member in names


def test_worktree_review_package_is_a_tracked_files_allowlist(tmp_path: Path) -> None:
    names = _build("worktree", tmp_path)
    manifest = tmp_path / "audio-platform-review.zip.manifest.json"
    assert manifest.is_file(), "worktree mode must emit an explicit manifest"
    assert set(names) <= _tracked_files()
    assert source_package.forbidden_paths(names) == []


def test_forbidden_path_detector_anchors_runtime_to_root_only() -> None:
    dirty = [
        "README.md",
        ".env",
        "apps/ops-web/node_modules/react/index.js",
        "runtime/dev.sqlite3",
        "config/.env.local",
        "tools/export.env.local",
    ]
    found = source_package.forbidden_paths(dirty)
    assert ".env" in found
    assert "runtime/dev.sqlite3" in found
    assert "apps/ops-web/node_modules/react/index.js" in found
    assert "config/.env.local" in found
    assert "tools/export.env.local" in found
    # Legitimate tracked source and normal docs never trip the detector.
    assert (
        source_package.forbidden_paths(
            [
                "packages/adapters/src/adapters/runtime/health.py",
                "docs/development/SOURCE-PACKAGE-POLICY.md",
            ]
        )
        == []
    )


def test_packager_rejects_unknown_source_mode() -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--source", "bogus"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
