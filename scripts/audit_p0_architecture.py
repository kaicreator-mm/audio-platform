"""Mechanical P0 architecture audit: no compatibility repository expansion.

Gate source (repo-defined, not invented here):
``docs/validation/RELEASE-GATES.md`` / ``docs/implementation/v1.5/05_RELEASE_GATES.md``
P0 criterion "no compatibility repository expansion", clarified by
``01_ARCHITECTURE_DECISIONS.md`` #7 ("New Harness code must not expand
compatibility repository usage") and P1-10's acceptance rule
("`service.repository.*` additions == 0").

The v1.4 compatibility surface is the giant facade pair in the burmese_music
vertical: ``persistence/repository.py`` (SQLAlchemy + in-memory library
repository) and ``application/library.py`` (LibraryService). The audit is
mechanical, in two checks:

1. FACADE SURFACE (AST diff against the frozen baseline commit recorded in
   ``docs/implementation/v1.5/BASELINE.md`` and pinned by
   ``tests/test_v15_task_guard.py``): the public surface of each facade
   module -- module-level functions/classes and every class's public methods,
   properties and attributes -- may not GROW. Removals are fine (that is the
   strangler direction); additions are the violation.
2. NEW-CODE SCAN: every production Python file that does not exist at the
   baseline commit must not lean on the compatibility facade: no
   ``LibraryService`` reference, no import of ``burmese_music.persistence``
   repository modules. New harness code reaches storage through scoped
   ports/stores only. (Reusing the existing durable-job transitions is the
   mandated "reuse Redis/RQ jobs" path and is not a facade expansion.)

Output: a human-readable report (pass/fail per check, the measured surface
sizes, offenders). ``--json`` emits the same report as a JSON document.
Exit code 0 iff every check passes.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The original frozen v1.4 baseline HEAD (BASELINE.md / tests/test_v15_task_guard.py).
# Source packages may intentionally carry only an imported baseline commit; in that
# case ``resolve_baseline_rev`` falls back to the repository root commit.
BASELINE_REV = "0a70f20fa7546f1e40e9c719fc3bdff1cc7a3e98"

#: The compatibility facade modules the gate protects.
FACADE_MODULES: tuple[str, ...] = (
    "verticals/burmese-music/src/burmese_music/persistence/repository.py",
    "verticals/burmese-music/src/burmese_music/application/library.py",
)

#: Production trees whose NEW (post-baseline) files must stay facade-free.
NEW_CODE_ROOTS: tuple[str, ...] = ("packages", "verticals", "apps", "tools")

#: What "leaning on the facade" means mechanically, checked over the file's
#: AST (docstring/comment MENTIONS do not count; code references do):
#: * any import whose module is the facade persistence package;
#: * any ``LibraryService`` name or attribute reference in code.
_FACADE_PERSISTENCE_PREFIX = "burmese_music.persistence"
_FACADE_SERVICE_NAME = "LibraryService"


def _facade_references(tree: ast.Module) -> list[str]:
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith(_FACADE_PERSISTENCE_PREFIX):
                    offenders.append(f"facade repository import ({alias.name!r})")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.startswith(_FACADE_PERSISTENCE_PREFIX):
                offenders.append(f"facade repository import ({module!r})")
        elif isinstance(node, ast.Name) and node.id == _FACADE_SERVICE_NAME:
            offenders.append("LibraryService reference")
        elif isinstance(node, ast.Attribute) and node.attr == _FACADE_SERVICE_NAME:
            offenders.append("LibraryService reference")
    return sorted(set(offenders))


@dataclass
class AuditReport:
    checks: dict[str, bool] = field(default_factory=dict)
    details: dict[str, object] = field(default_factory=dict)
    offenders: dict[str, list[str]] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def _git(*args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
    )
    if completed.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")
    return completed.stdout


def _git_ok(*args: str) -> bool:
    completed = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return completed.returncode == 0


def resolve_baseline_rev() -> str:
    """Return a usable baseline for full-history and source-package clones.

    The canonical historical SHA is preferred. Clean source baselines created for
    local development may not include that ancestor, so the root commit becomes
    the mechanical comparison point if it contains both protected facade files.
    """
    candidates: list[str] = []
    if _git_ok("cat-file", "-e", f"{BASELINE_REV}^{{commit}}"):
        candidates.append(BASELINE_REV)
    roots = _git("rev-list", "--max-parents=0", "HEAD").splitlines()
    candidates.extend(rev for rev in roots if rev not in candidates)
    for rev in candidates:
        paths = set(_git("ls-tree", "-r", "--name-only", rev).splitlines())
        if all(path in paths for path in FACADE_MODULES):
            return rev
    raise RuntimeError(
        "no usable architecture-audit baseline contains the protected facade modules"
    )


def baseline_paths(baseline_rev: str) -> set[str]:
    return set(_git("ls-tree", "-r", "--name-only", baseline_rev).splitlines())


def _public_surface(source: str) -> dict[str, tuple[str, ...]]:
    """Public facade surface as {scope: member names}.

    ``scope`` is either the module (``"<module>"``) or a top-level class
    name. Members are public function/class names at module level and public
    methods/attributes inside each class (properties included via their
    getter names).
    """

    surface: dict[str, tuple[str, ...]] = {}
    tree = ast.parse(source)
    module_members: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"):
                module_members.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("_"):
                    module_members.append(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if not node.target.id.startswith("_"):
                module_members.append(node.target.id)
    surface["<module>"] = tuple(sorted(set(module_members)))
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        members: list[str] = []
        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not child.name.startswith("_"):
                    members.append(child.name)
            elif isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name) and not target.id.startswith("_"):
                        members.append(target.id)
            elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                if not child.target.id.startswith("_"):
                    members.append(child.target.id)
        surface[node.name] = tuple(sorted(set(members)))
    return surface


def audit_facade_surface(report: AuditReport, baseline_rev: str) -> None:
    grew: list[str] = []
    shrunk: list[str] = []
    surface_sizes: dict[str, dict[str, int]] = {}
    for rel_path in FACADE_MODULES:
        baseline_source = _git("show", f"{baseline_rev}:{rel_path}")
        current_source = (ROOT / rel_path).read_text(encoding="utf-8")
        baseline = _public_surface(baseline_source)
        current = _public_surface(current_source)
        surface_sizes[rel_path] = {
            scope: len(members) for scope, members in sorted(current.items())
        }
        for scope, members in current.items():
            allowed = baseline.get(scope, ())
            added = sorted(set(members) - set(allowed))
            removed = sorted(set(allowed) - set(members))
            if added:
                grew.append(f"{rel_path}::{scope} +{added}")
            if removed:
                shrunk.append(f"{rel_path}::{scope} -{removed}")
        new_scopes = sorted(set(current) - set(baseline))
        if new_scopes:
            grew.append(f"{rel_path} new public scopes {new_scopes}")
    report.checks["facade_surface_did_not_grow"] = not grew
    report.details["facade_surface"] = {
        "requested_baseline_rev": BASELINE_REV,
        "baseline_rev": baseline_rev,
        "modules": FACADE_MODULES,
        "current_public_members_per_scope": surface_sizes,
        "shrunk_scopes": shrunk,  # strangler direction: allowed, reported
    }
    report.offenders.setdefault("facade_surface_did_not_grow", []).extend(grew)


def _is_test_path(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    return "tests" in parts or "test" in Path(rel_path).stem.split("_")[:1]


def audit_new_code(report: AuditReport, baseline_rev: str) -> None:
    baseline = baseline_paths(baseline_rev)
    offenders: list[str] = []
    new_files: list[str] = []
    for root in NEW_CODE_ROOTS:
        for path in sorted((ROOT / root).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            rel_path = path.relative_to(ROOT).as_posix()
            if rel_path in baseline or _is_test_path(rel_path):
                continue
            new_files.append(rel_path)
            references = _facade_references(ast.parse(path.read_text(encoding="utf-8")))
            offenders.extend(f"{rel_path}: {reference}" for reference in references)
    report.checks["new_code_never_uses_the_compatibility_facade"] = not offenders
    report.details["new_code"] = {
        "scanned_roots": NEW_CODE_ROOTS,
        "production_py_files_added_since_baseline": len(new_files),
    }
    report.offenders.setdefault("new_code_never_uses_the_compatibility_facade", []).extend(
        offenders
    )


def run_audit() -> AuditReport:
    report = AuditReport()
    baseline_rev = resolve_baseline_rev()
    audit_facade_surface(report, baseline_rev)
    audit_new_code(report, baseline_rev)
    return report


def render(report: AuditReport) -> str:
    baseline_rev = report.details.get("facade_surface", {}).get("baseline_rev", BASELINE_REV)
    lines = [
        "P0 architecture audit -- no compatibility repository expansion",
        f"baseline commit: {baseline_rev}",
        "",
    ]
    facade = report.details.get("facade_surface", {})
    lines.append(
        "1. facade surface (AST public-member diff vs baseline): "
        + ("PASS" if report.checks.get("facade_surface_did_not_grow") else "FAIL")
    )
    for module, scopes in facade.get("current_public_members_per_scope", {}).items():  # type: ignore[union-attr]
        rendered = ", ".join(f"{scope}:{count}" for scope, count in scopes.items())
        lines.append(f"   {module}")
        lines.append(f"     public members -> {rendered}")
    shrunk = facade.get("shrunk_scopes") or []  # type: ignore[union-attr]
    lines.append(f"     shrunk scopes (allowed strangler direction): {len(shrunk)}")
    for entry in shrunk[:10]:
        lines.append(f"       {entry}")
    lines.append("")
    lines.append(
        "2. new code vs compatibility facade: "
        + ("PASS" if report.checks.get("new_code_never_uses_the_compatibility_facade") else "FAIL")
    )
    new_code = report.details.get("new_code", {})
    lines.append(
        "   production .py files added since baseline: "
        f"{new_code.get('production_py_files_added_since_baseline')}"  # type: ignore[union-attr]
    )
    lines.append("")
    for check, _ok in sorted(report.checks.items()):
        for offender in report.offenders.get(check, []):
            lines.append(f"VIOLATION [{check}]: {offender}")
    lines.append("")
    lines.append("audit result: " + ("PASS" if report.passed else "FAIL"))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args()

    report = run_audit()
    if args.json:
        print(
            json.dumps(
                {
                    "passed": report.passed,
                    "checks": report.checks,
                    "details": report.details,
                    "offenders": report.offenders,
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(render(report))
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
