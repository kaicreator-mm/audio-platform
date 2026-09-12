from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "docs/exec-plans/active/0003-internal-app-luna-work-packages.md"
EVIDENCE = ROOT / "docs/evidence/internal-app/baseline.json"


def _load() -> dict[str, Any]:
    value = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _expected_write_targets() -> set[str]:
    targets: set[str] = set()
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| LUN-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        assert len(cells) == 5, line
        targets.update(re.findall(r"`([^`]+)`", cells[3]))
    return targets


def test_baseline_uses_the_machine_readable_schema() -> None:
    data = _load()
    assert data["schema"] == "audio-platform.current-baseline/v1"
    datetime.fromisoformat(data["observed_at"])

    sources = data["sources"]
    assert isinstance(sources, list) and sources
    for source in sources:
        assert set(source) == {"path", "sha256"}
        path = ROOT / source["path"]
        assert path.is_file()
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])

    commands = data["commands"]
    assert isinstance(commands, list) and commands
    required_commands = {
        "uv --version",
        "git status --short",
        "uv lock --check",
        "uv sync --locked",
        "uv run apx status",
        "uv run apx specs",
    }
    assert required_commands <= {entry["command"] for entry in commands}
    for entry in commands:
        assert set(entry) == {"command", "exit_code", "output"}
        assert isinstance(entry["command"], str) and entry["command"]
        assert isinstance(entry["exit_code"], int)
        assert isinstance(entry["output"], str)

    tools = data["tools"]
    assert isinstance(tools, dict)
    for name in ("uv", "python", "ruff", "pyright", "pytest"):
        assert isinstance(tools.get(name), str) and tools[name]
    assert isinstance(data["worktree"]["status"], list)


def test_every_plan_write_target_has_a_baseline_state() -> None:
    data = _load()
    records = data["write_targets"]
    assert isinstance(records, list) and records
    by_path = {entry["path"]: entry for entry in records}
    assert len(by_path) == len(records)
    assert set(by_path) == _expected_write_targets()

    for path, entry in by_path.items():
        assert set(entry) in (
            {"path", "state", "sha256", "porcelain_status"},
            {"path", "state", "porcelain_status"},
        )
        assert path == path.replace("\\", "/") and not path.startswith("/")
        assert entry["state"] in {"absent", "present"}
        assert isinstance(entry["porcelain_status"], str)
        if entry["state"] == "present":
            assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
            assert (ROOT / path).is_file()
        else:
            assert "sha256" not in entry


def test_present_records_retain_lowercase_sha256_digests() -> None:
    data = _load()
    for entry in data["write_targets"]:
        if entry["state"] != "present":
            continue
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
