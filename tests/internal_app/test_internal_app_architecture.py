"""Static architecture gates for the internal application boundaries (P2-07).

These are import-graph gates using the same AST technique as
``tests/test_boundary.py``: parse source and assert which layers may reference
which others.  No line-count heuristics and no blacklisted-word scanning -- the
import graph is objective evidence that the v1.3 decomposition (P2-03..P2-06)
cannot slide back into a monolithic store.

Enforced rules (each mapped to one test):

- application modules do not import SQLAlchemy/FastAPI/Redis/RQ/S3 SDK;
- application modules do not import the persistence package directly (the
  only permitted coupling direction is the ``application.ports`` protocols,
  implemented by persistence);
- the migrated use-case packages never name the concrete store classes, so
  new code reaches repositories through ports/duck-typed ``service.repository``
  access, never through constructors;
- transport routes never import ORM/Core model modules;
- persistence never imports Burmese product policy (domain) and only imports
  ``application.ports`` (implementing the port protocols), never use cases;
- the concrete store classes are only named at composition roots inside the
  apps.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

BURMESE = ROOT / "verticals/burmese-music/src/burmese_music"
APPLICATION = BURMESE / "application"
PERSISTENCE = BURMESE / "persistence"

# Third-party SDK top levels that must never appear inside application code.
# Application modules are transport-neutral and storage/provider-neutral;
# these SDKs are owned by the persistence/adapters layers only.
FORBIDDEN_SDK_ROOTS = {"sqlalchemy", "fastapi", "starlette", "redis", "rq", "boto3"}

# Concrete store classes that may only be constructed at composition roots.
CONCRETE_REPOSITORIES = {"SqlAlchemyLibraryRepository", "InMemoryLibraryRepository"}

# The only app modules that may name a concrete store: they wire the store
# into the service facade / dependency container at startup.
COMPOSITION_ROOTS = {
    ROOT / "apps/worker/src/audio_platform_worker/main.py",
    ROOT / "apps/ops-api/src/audio_platform_ops_api/dependencies.py",
}

# App package roots: (src dir, module prefix).  Used by the transport-route
# gate so relative imports inside each app resolve to full module names.
APP_SRC_ROOTS = tuple(
    (src, module) for src in sorted((ROOT / "apps").glob("*/src/*")) for module in [src.name]
)

# P2-03..P2-05 carved these packages out of LibraryService.  Empty today:
# LibraryService compatibility delegation is being strangled, and no
# application module imports persistence at all.  If a carve-out ever becomes
# strictly necessary it must be reviewed here first, not silently widened.
PERMITTED_PERSISTENCE_APPLICATION_MODULES: frozenset[str] = frozenset()

MIGRATED_USE_CASE_PACKAGES = tuple(
    APPLICATION / name for name in ("ingestion", "jobs", "analysis", "generation")
)


def _package_of(path: Path, root: Path, prefix: str) -> str:
    """Full module name of the package that contains ``path`` under ``root``."""
    parent = path.parent
    while parent != root and not (parent / "__init__.py").exists():
        parent = parent.parent
    rel = parent.relative_to(root)
    return prefix if not rel.parts else f"{prefix}.{'.'.join(rel.parts)}"


def _imports_in_file(path: Path, package: str) -> set[str]:
    """Import target module names from one source file, relative resolved."""
    imported: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                if node.module:
                    imported.add(node.module)
            elif node.module:
                parts = package.split(".")
                depth = max(0, len(parts) - (node.level - 1))
                imported.add(".".join(parts[:depth] + node.module.split(".")))
    return imported


def _resolved_imports_by_file(root: Path, prefix: str) -> dict[Path, set[str]]:
    return {
        path: _imports_in_file(path, _package_of(path, root, prefix))
        for path in sorted(root.rglob("*.py"))
    }


def _resolved_imports(root: Path, prefix: str) -> set[str]:
    return {name for names in _resolved_imports_by_file(root, prefix).values() for name in names}


def _is_persistence(module_name: str) -> bool:
    return module_name == "burmese_music.persistence" or module_name.startswith(
        "burmese_music.persistence."
    )


def _source_files(root: Path) -> list[Path]:
    return sorted(root.rglob("*.py"))


def _names_mentioned(path: Path, names: set[str]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return [name for name in names if name in text]


def test_application_modules_never_import_transport_or_storage_sdks() -> None:
    imported = _resolved_imports(APPLICATION, "burmese_music.application")
    hit = sorted(i for i in imported if i.split(".")[0] in FORBIDDEN_SDK_ROOTS)
    assert not hit, (
        "application code must stay transport-neutral and storage/provider-neutral:\n"
        + "\n  ".join(hit)
    )


def test_application_modules_never_import_persistence_directly() -> None:
    imported = _resolved_imports(APPLICATION, "burmese_music.application")
    unallowed = sorted(
        i
        for i in imported
        if _is_persistence(i) and i not in PERMITTED_PERSISTENCE_APPLICATION_MODULES
    )
    assert not unallowed, (
        "application modules must reach data through ports, not the persistence "
        "package:\n" + "\n  ".join(unallowed)
    )


def test_migrated_use_case_packages_never_name_concrete_repositories() -> None:
    violations: list[str] = []
    for pkg in MIGRATED_USE_CASE_PACKAGES:
        for path in _source_files(pkg):
            for name in _names_mentioned(path, CONCRETE_REPOSITORIES):
                violations.append(f"{path.relative_to(ROOT)} mentions {name}")
    assert not violations, (
        "migrated use cases must use UoW/repository ports, never concrete stores:\n"
        + "\n  ".join(violations)
    )


def test_transport_routes_never_import_orm_or_core_model_modules() -> None:
    violations: list[str] = []
    for src_dir, module_prefix in APP_SRC_ROOTS:
        for path, imports in _resolved_imports_by_file(src_dir, module_prefix).items():
            if "routes" in path.parts:
                violations.extend(
                    f"{path.relative_to(ROOT)} imports {name}"
                    for name in sorted(imports)
                    if _is_persistence(name)
                )
    assert not violations, (
        "routes must talk to application services/ports, never persistence "
        "models or the compatibility store:\n" + "\n  ".join(violations)
    )


def test_persistence_never_imports_burmese_product_policy_or_use_cases() -> None:
    violations: list[str] = []
    for name in sorted(_resolved_imports(PERSISTENCE, "burmese_music.persistence")):
        if name.startswith("burmese_music.domain"):
            violations.append(f"{name}: domain policy must not live in persistence")
        from_application = name.startswith("burmese_music.application")
        from_ports = name.startswith("burmese_music.application.ports")
        if from_application and not from_ports:
            violations.append(f"{name}: use cases must not be imported by persistence")
    assert not violations, (
        "persistence implements ports and tables; it must not contain Burmese "
        "product policy:\n" + "\n  ".join(violations)
    )


def test_concrete_store_only_named_at_composition_roots_inside_apps() -> None:
    violations: list[str] = []
    for path in sorted((ROOT / "apps").rglob("*.py")):
        if "routes" in path.parts or "static" in path.parts or path in COMPOSITION_ROOTS:
            continue
        for name in _names_mentioned(path, CONCRETE_REPOSITORIES):
            violations.append(f"{path.relative_to(ROOT)} names {name}")
    assert not violations, "the concrete store is wired at composition roots only:\n" + "\n  ".join(
        violations
    )


def test_ports_declare_no_connection_or_session_types() -> None:
    import re

    for path in _source_files(APPLICATION / "ports"):
        text = path.read_text(encoding="utf-8")
        for pattern in (r"\bsqlalchemy\.engine\b", r"\bConnection\b", r"\bSession\b"):
            match = re.search(pattern, text)
            assert match is None, (
                f"{path.relative_to(ROOT)} leaks a connection/session type into a port: "
                f"found {match.group()!r}"
            )
