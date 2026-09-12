from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "internal_app_backup_restore_drill",
    Path(__file__).resolve().parents[2] / "scripts/internal_app_backup_restore_drill.py",
)
assert _SPEC is not None and _SPEC.loader is not None
drill = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(drill)


def test_backup_restore_drill_preserves_every_synthetic_hash(tmp_path: Path) -> None:
    result = drill.run_drill(tmp_path, run_id="fixture-001")

    assert result["status"] == "passed"
    assert result["record_count"] == 3
    assert result["object_count"] == 2
    assert result["source_intact"] is True
    assert result["elapsed_seconds"] < 900


def test_backup_restore_rejects_scoped_run_id(tmp_path: Path) -> None:
    with pytest.raises(drill.BackupDrillError, match="run_id"):
        drill.run_drill(tmp_path, run_id="../outside")
