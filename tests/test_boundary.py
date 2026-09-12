"""The platform/vertical boundary, checked by DEPENDENCY DIRECTION.

The previous version scanned for a blacklist of music words -- and missed NOTES,
PERFORMANCE_IMPORT, DIAGNOSIS and ORDER sitting in core enums the whole time.
Guessing which English words are musical is not a strategy; it produced false
confidence.

The import graph is objective. The word list stays as a second line of defence
(test_vocabulary.py), but this is the primary check.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

PACKAGE_ROOTS = {
    "media_core": ROOT / "packages/media-core/src/media_core",
    "audio_kernel": ROOT / "packages/audio-kernel/src/audio_kernel",
    "audio_harness": ROOT / "packages/audio-harness/src/audio_harness",
    "adapters": ROOT / "packages/adapters/src/adapters",
    "burmese_music": ROOT / "verticals/burmese-music/src/burmese_music",
    "eval_harness": ROOT / "tools/eval-harness/src/eval_harness",
    "audio_platform_cli": ROOT / "apps/cli/src/audio_platform_cli",
    "audio_platform_api": ROOT / "apps/api/src/audio_platform_api",
    "audio_platform_ops_api": ROOT / "apps/ops-api/src/audio_platform_ops_api",
    "audio_platform_worker": ROOT / "apps/worker/src/audio_platform_worker",
}

# What each distribution is ALLOWED to import from the workspace.
ALLOWED: dict[str, set[str]] = {
    "media_core": set(),  # depends on nothing
    "audio_kernel": {"media_core"},
    "audio_harness": set(),  # framework-neutral contracts (ADR-0033)
    "adapters": {"media_core"},
    "eval_harness": {"media_core"},
    "burmese_music": {"media_core", "audio_kernel", "adapters"},
    "audio_platform_cli": {"media_core", "burmese_music", "eval_harness"},
    "audio_platform_api": {"adapters"},
    # ops-api hosts the Harness registry/API: application layers bind the
    # framework-neutral harness contracts to stores (orchestrator decision, wave-1 gate).
    "audio_platform_ops_api": {"adapters", "burmese_music", "audio_harness"},
    # the worker binds harness replay jobs to the same framework-neutral core
    # (P0-14): RQ/dispatch stay the only workflow engine, replay is read-only.
    "audio_platform_worker": {"adapters", "burmese_music", "audio_harness"},
}

WORKSPACE = set(PACKAGE_ROOTS)


def _imports(pkg_dir: Path) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for path in pkg_dir.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names: list[str] = []
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for n in names:
                top = n.split(".")[0]
                if top in WORKSPACE:
                    found.add((str(path.relative_to(ROOT)), top))
    return found


@pytest.mark.parametrize("pkg", sorted(ALLOWED), ids=str)
def test_dependency_direction(pkg: str) -> None:
    allowed = ALLOWED[pkg] | {pkg}
    violations = [f"{p} -> {t}" for p, t in _imports(PACKAGE_ROOTS[pkg]) if t not in allowed]
    assert not violations, (
        f"{pkg} may only import {sorted(ALLOWED[pkg]) or 'nothing'}:\n  "
        + "\n  ".join(sorted(violations))
    )


def test_platform_never_imports_a_vertical() -> None:
    for pkg in ("media_core", "audio_kernel", "audio_harness", "adapters", "eval_harness"):
        offenders = [f"{p} -> {t}" for p, t in _imports(PACKAGE_ROOTS[pkg]) if t == "burmese_music"]
        assert not offenders, "dependency points the wrong way:\n  " + "\n  ".join(offenders)


def test_no_shared_domain_package() -> None:
    """Song and Catalog belong to the vertical; a root /domain would drag them
    back out."""
    assert not (ROOT / "domain").exists()
    assert not (ROOT / "packages" / "domain").exists()


def test_every_package_declares_its_dependencies() -> None:
    """The graph above must match what the pyproject files actually say,
    otherwise the test is checking a convention rather than a real boundary."""
    import tomllib

    dist_to_module = {
        "media-core": "media_core",
        "audio-kernel": "audio_kernel",
        "audio-harness": "audio_harness",
        "adapters": "adapters",
        "burmese-music": "burmese_music",
        "eval-harness": "eval_harness",
        "audio-platform-cli": "audio_platform_cli",
        "audio-platform-api": "audio_platform_api",
        "audio-platform-ops-api": "audio_platform_ops_api",
        "audio-platform-worker": "audio_platform_worker",
    }
    for pyproject in ROOT.rglob("*/pyproject.toml"):
        if "/.venv/" in str(pyproject):
            continue
        data = tomllib.loads(pyproject.read_text())
        name = data.get("project", {}).get("name")
        module = dist_to_module.get(name)
        if module is None:
            continue
        declared = {
            dist_to_module[d]
            for d in data["project"].get("dependencies", [])
            if d in dist_to_module
        }
        assert declared == ALLOWED[module], (
            f"{name}: pyproject declares {sorted(declared)} but the architecture "
            f"rule says {sorted(ALLOWED[module])}"
        )
