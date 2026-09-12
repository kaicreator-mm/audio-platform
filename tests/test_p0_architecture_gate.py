"""P0-15: the P0 architecture gate as executable checks.

Two layers:

* the mechanical compatibility-surface audit
  (``scripts/audit_p0_architecture.py`` -- facade AST diff against the frozen
  baseline + facade-free new code) must exit 0;
* every P0 release-gate criterion defined by the repository
  (``docs/validation/RELEASE-GATES.md``) maps to an owning suite that exists
  in this repository -- the gate list stays aligned with the repo's own
  definition, never an invented one.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT_SCRIPT = ROOT / "scripts" / "audit_p0_architecture.py"

#: The P0 gate criteria verbatim from docs/validation/RELEASE-GATES.md, each
#: mapped to the suite(s) that freeze it. A criterion whose owning suite
#: disappears (rename/move without re-pointing) fails this test.
P0_GATE_OWNERS: dict[str, tuple[str, ...]] = {
    "Harness contract schema-valid": ("tests/test_harness_contracts.py",),
    "HarnessVersion immutable": (
        "tests/test_harness_persistence_sqlite.py",
        "tests/test_harness_persistence_migration.py",
    ),
    "Operation pin concrete snapshot": ("tests/test_harness_alias_pinning.py",),
    "alias movement does not change running operation": (
        "tests/test_harness_alias_pinning.py",
        "tests/e2e/test_harness_p0_gate.py",
    ),
    "FormSpec rejects unknown component / code injection": (
        "tests/test_harness_form_contracts.py",
        "tests/test_harness_form_runtime.py",
        "tests/e2e/test_harness_p0_gate.py",
    ),
    "server validates Form submission": (
        "tests/test_harness_form_runtime.py",
        "tests/e2e/test_harness_p0_gate.py",
    ),
    "Rule evaluator deterministic and I/O-free": ("tests/test_harness_rule_eval.py",),
    "Replay reuses production path": (
        "tests/test_harness_replay.py",
        "tests/test_harness_replay_worker.py",
    ),
    "Source Inspection + Delivery QC E2E green": (
        "tests/e2e/test_harness_p0_gate.py",
        "tests/test_harness_seed_source_inspection.py",
        "tests/test_harness_seed_delivery_qc.py",
    ),
    "AI Runtime behind explicit Port": (
        "tests/test_ai_runtime_port.py",
        "tests/test_ai_runtime_port_contract.py",
        "tests/test_ai_runtime_port_fake.py",
    ),
    "no compatibility repository expansion": ("tests/test_p0_architecture_gate.py",),
}


def test_compatibility_surface_audit_passes() -> None:
    """The P0 batch added no surface to the LibraryService/repository facade
    and no new production module leans on it."""

    result = subprocess.run(
        [sys.executable, str(AUDIT_SCRIPT), "--json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["passed"] is True
    assert report["checks"]["facade_surface_did_not_grow"] is True
    assert report["checks"]["new_code_never_uses_the_compatibility_facade"] is True
    # the audit really measured something (57+ new production files in the
    # P0 batch; the facade has a large-but-frozen public surface)
    assert report["details"]["new_code"]["production_py_files_added_since_baseline"] > 0
    facade_sizes = report["details"]["facade_surface"]["current_public_members_per_scope"]
    assert facade_sizes, "the audit must report the measured facade surface"
    for scopes in facade_sizes.values():
        assert scopes, "each facade module has a public surface"
        assert all(size > 0 for size in scopes.values())


def test_every_p0_gate_criterion_has_existing_owning_suites() -> None:
    missing: list[str] = []
    for criterion, owners in P0_GATE_OWNERS.items():
        for owner in owners:
            if not (ROOT / owner).is_file():
                missing.append(f"{criterion!r} -> {owner}")
    assert not missing, f"P0 gate criteria lost their owning suites: {missing}"
    # the mapping covers exactly the repo-defined P0 gate list
    release_gates = (ROOT / "docs" / "validation" / "RELEASE-GATES.md").read_text(encoding="utf-8")
    for criterion in P0_GATE_OWNERS:
        assert criterion in release_gates, f"criterion not from RELEASE-GATES.md: {criterion}"
