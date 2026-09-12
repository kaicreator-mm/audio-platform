from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "rehearse_internal_app_rollback",
    Path(__file__).resolve().parents[2] / "scripts/rehearse_internal_app_rollback.py",
)
assert _SPEC is not None and _SPEC.loader is not None
rehearsal = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rehearsal
_SPEC.loader.exec_module(rehearsal)


def test_rollback_rehearsal_proves_additive_schema_compatibility(tmp_path: Path) -> None:
    runbook = tmp_path / "rollback.md"
    runbook.write_text(
        "Keep the external services running; use a corrective migration.\n", encoding="utf-8"
    )

    result = rehearsal.run_rehearsal(runbook=runbook, work_dir=tmp_path / "fixture")

    assert result["status"] == "passed"
    assert result["forward_compatible"] is True
    assert result["forbidden_command_count"] == 0


def test_rollback_rehearsal_rejects_destructive_commands(tmp_path: Path) -> None:
    runbook = tmp_path / "rollback.md"
    runbook.write_text("safe\n", encoding="utf-8")

    with pytest.raises(rehearsal.RollbackRehearsalError, match="forbidden"):
        rehearsal.run_rehearsal(
            runbook=runbook,
            work_dir=tmp_path / "fixture",
            commands=["alembic downgrade -1"],
        )
