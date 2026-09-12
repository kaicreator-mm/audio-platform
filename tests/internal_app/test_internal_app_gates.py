from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

_CHECKER_SPEC = importlib.util.spec_from_file_location(
    "check_internal_app_gates",
    Path(__file__).resolve().parents[2] / "scripts/check_internal_app_gates.py",
)
assert _CHECKER_SPEC is not None and _CHECKER_SPEC.loader is not None
checker = importlib.util.module_from_spec(_CHECKER_SPEC)
_CHECKER_SPEC.loader.exec_module(checker)


DECISION = """Schema: audio-platform.internal-app-decision/v1
Gate: HCD-99
Status: accepted
Accepted by: test-owner
Accepted at: 2026-08-27T00:00:00+06:30
Decision reference: adr/test.md

## Exact values
test values
## Interfaces and states
test states
## Errors and failure policy
test errors
## Persistence and transaction owner
test persistence
## Exact files and commands
test commands
## Acceptance fixtures
test fixtures
## Compatibility and migration
test compatibility
## Excluded choices
test exclusions
"""


def _write_fixture(
    root: Path,
    *,
    status: str = "accepted",
    artifact_schema: str = "audio-platform.internal-app-decision/v1",
    evidence: str = DECISION,
    required_input: str = "input.txt",
) -> Path:
    (root / "adr").mkdir()
    (root / "adr/test.md").write_text("test decision", encoding="utf-8")
    (root / "input.txt").write_text("input", encoding="utf-8")
    evidence_path = root / "evidence.md"
    evidence_path.write_bytes(evidence.encode("utf-8"))
    accepted = status == "accepted"
    metadata = {
        "accepted_by": "test-owner" if accepted else "",
        "accepted_at": "2026-08-27T00:00:00+06:30" if accepted else "",
        "decision_ref": "adr/test.md" if accepted else "",
        "evidence_sha256": hashlib.sha256(evidence.encode("utf-8")).hexdigest() if accepted else "",
    }
    registry = root / "registry.toml"
    registry.write_text(
        "\n".join(
            [
                'schema = "audio-platform.internal-app-gates/v1"',
                'plan = "plan.md"',
                "",
                "[[gates]]",
                'id = "HCD-99"',
                f'status = "{status}"',
                f"contract_complete = {str(accepted).lower()}",
                'owner = "test-owner"',
                'evidence = "evidence.md"',
                f'artifact_schema = "{artifact_schema}"',
                f'accepted_by = "{metadata["accepted_by"]}"',
                f'accepted_at = "{metadata["accepted_at"]}"',
                f'decision_ref = "{metadata["decision_ref"]}"',
                f'evidence_sha256 = "{metadata["evidence_sha256"]}"',
                f'required_inputs = ["{required_input}"]',
            ]
        ),
        encoding="utf-8",
    )
    (root / "plan.md").write_text("# test plan\n", encoding="utf-8")
    return registry


def test_current_registry_reports_pending_without_treating_it_as_success(capsys) -> None:
    code = checker.main(
        [
            "--registry",
            "docs/exec-plans/active/0003-internal-app-gates.toml",
            "--require",
            "HUMAN-01",
            "--require",
            "HUMAN-01",
        ]
    )
    assert code == 3
    assert capsys.readouterr().out.strip() == "HUMAN-01 pending"


def test_unknown_gate_is_a_registry_error(capsys) -> None:
    code = checker.main(
        [
            "--registry",
            "docs/exec-plans/active/0003-internal-app-gates.toml",
            "--require",
            "HCD-99",
        ]
    )
    assert code == 2
    assert capsys.readouterr().out.strip() == "registry invalid"


def test_accepted_decision_requires_matching_hash_and_inputs(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    registry = _write_fixture(tmp_path)
    assert checker.main(["--registry", "registry.toml", "--require", "HCD-99"]) == 0
    assert capsys.readouterr().out.strip() == "HCD-99 accepted"

    (tmp_path / "evidence.md").write_bytes((DECISION + "changed").encode("utf-8"))
    assert checker.main(["--registry", "registry.toml", "--require", "HCD-99"]) == 5
    assert capsys.readouterr().out.strip() == "HCD-99 invalid_evidence"
    assert registry.is_file()


def test_blocked_gate_has_higher_precedence_than_pending(capsys, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    registry = _write_fixture(tmp_path, status="blocked")
    assert checker.main(["--registry", registry.name, "--require", "HCD-99"]) == 4
    assert capsys.readouterr().out.strip() == "HCD-99 blocked"


def test_task_result_required_input_must_be_complete(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    registry = _write_fixture(tmp_path, required_input="input.txt")
    (tmp_path / "plan.md").write_text(
        "| LUN-PRE-01 | evidence | none | `input.txt` | `command` |\n", encoding="utf-8"
    )
    result_dir = tmp_path / "docs/exec-plans/results/0003"
    result_dir.mkdir(parents=True)
    (result_dir / "LUN-PRE-01.md").write_text("Status: blocked\n", encoding="utf-8")
    assert checker.main(["--registry", registry.name, "--require", "HCD-99"]) == 5
    assert capsys.readouterr().out.strip() == "HCD-99 invalid_evidence"


def test_task_result_accepts_parenthesized_full_check_summary(tmp_path) -> None:
    result = tmp_path / "result.md"
    result.write_text(
        """Status: complete
- Targeted: `pytest target.py` → exit 0
- Full check command 1: `check 1` → exit 0
- Full check command 2: `check 2` → exit 0
- Full check command 3: `check 3` → exit 0
- Full check command 4: `check 4` → exit 0
- Full check command 5: `pytest -q` → exit 0 (187 passed)
- Full-check aggregate: 0
""",
        encoding="utf-8",
    )

    assert checker._result_is_complete(result)


def test_seaweed_capability_schema_accepts_all_passed_observations(
    tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    capabilities = {
        name: {
            "status": "passed",
            "command": f"probe {name}",
            "exit_code": 0,
            "evidence": "not observed",
        }
        for name in (
            "metadata",
            "copy",
            "range",
            "presign_get",
            "presign_put",
            "multipart",
            "multipart_abort",
        )
    }
    evidence = {
        "schema": "audio-platform.seaweedfs-capabilities/v1",
        "gate": "HCD-99",
        "observed_at": "2026-08-27T00:00:00+06:30",
        "observed_by": "test-owner",
        "endpoint_fingerprint": "endpoint",
        "server_version": "unknown",
        "configuration_fingerprint": "configuration",
        "capabilities": capabilities,
        "cleanup": {"bucket": "test-bucket", "key": "test-key", "result": "not-run"},
    }
    raw = json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode("utf-8")
    (tmp_path / "adr").mkdir()
    (tmp_path / "adr/test.md").write_text("test decision", encoding="utf-8")
    (tmp_path / "input.txt").write_text("input", encoding="utf-8")
    (tmp_path / "evidence.json").write_bytes(raw)
    (tmp_path / "plan.md").write_text("# test plan\n", encoding="utf-8")
    (tmp_path / "registry.toml").write_text(
        "\n".join(
            [
                'schema = "audio-platform.internal-app-gates/v1"',
                'plan = "plan.md"',
                "",
                "[[gates]]",
                'id = "HCD-99"',
                'status = "accepted"',
                "contract_complete = true",
                'owner = "test-owner"',
                'evidence = "evidence.json"',
                'artifact_schema = "audio-platform.seaweedfs-capabilities/v1"',
                'accepted_by = "test-owner"',
                'accepted_at = "2026-08-27T00:00:00+06:30"',
                'decision_ref = "adr/test.md"',
                f'evidence_sha256 = "{hashlib.sha256(raw).hexdigest()}"',
                'required_inputs = ["input.txt"]',
            ]
        ),
        encoding="utf-8",
    )
    assert checker.main(["--registry", "registry.toml", "--require", "HCD-99"]) == 0
    assert capsys.readouterr().out.strip() == "HCD-99 accepted"

    capabilities["multipart"]["status"] = "unknown"
    unknown_raw = json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with pytest.raises(checker.EvidenceError, match="unpassed capability"):
        checker._validate_seaweed_evidence({"id": "HCD-99"}, unknown_raw)
