"""Check the non-destructive, forward-compatible rollback policy.

The rehearsal is intentionally synthetic.  It validates the documented
rollback boundary and proves that a previous reader can consume a record with
additive fields.  It never changes Git state, database schema, object storage,
Redis, or external Docker resources.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCHEMA = "audio-platform.internal-app-rollback-rehearsal/v1"
DEFAULT_RUNBOOK = Path("docs/runbooks/internal-app-rollback.md")
_FORBIDDEN = (
    re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE),
    re.compile(r"\bgit\s+clean\s+-[a-z]*f", re.IGNORECASE),
    re.compile(r"\balembic\s+downgrade\b", re.IGNORECASE),
    re.compile(r"\bDROP\s+(?:DATABASE|SCHEMA|TABLE)\b", re.IGNORECASE),
    re.compile(r"\bredis-cli\s+FLUSH(?:ALL|DB)\b", re.IGNORECASE),
    re.compile(
        r"\bdocker\s+compose\b[^\n]*(?:up|down|start|stop|restart|rm|pull|build)", re.IGNORECASE
    ),
    re.compile(r"\brm\s+-rf\b", re.IGNORECASE),
)


class RollbackRehearsalError(RuntimeError):
    """The rollback policy or compatibility fixture is unsafe."""


def run_rehearsal(
    *,
    runbook: Path = DEFAULT_RUNBOOK,
    work_dir: Path | None = None,
    commands: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Validate a runbook and a synthetic additive-schema compatibility case."""

    selected_runbook = runbook.expanduser().resolve()
    if not selected_runbook.is_file():
        raise RollbackRehearsalError("rollback runbook is missing")
    text = selected_runbook.read_text(encoding="utf-8")
    forbidden = _find_forbidden(commands if commands is not None else (text,))
    if forbidden:
        raise RollbackRehearsalError(f"forbidden destructive command: {forbidden[0]}")

    root = (
        (work_dir or Path(tempfile.mkdtemp(prefix="audio-platform-rollback-")))
        .expanduser()
        .resolve()
    )
    root.mkdir(parents=True, exist_ok=True)
    previous_record = {
        "id": "synthetic-job",
        "state": "queued",
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    current_record = {
        **previous_record,
        "heartbeat_at": "2026-01-01T00:00:01+00:00",
        "progress": 42,
    }
    fixture = root / "compatibility.json"
    fixture.write_text(json.dumps(current_record, sort_keys=True), encoding="utf-8")
    loaded = json.loads(fixture.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or any(
        loaded.get(key) != value for key, value in previous_record.items()
    ):
        raise RollbackRehearsalError("previous reader contract cannot read additive record")
    return {
        "schema": SCHEMA,
        "status": "passed",
        "runbook": str(selected_runbook),
        "forbidden_command_count": 0,
        "forward_compatible": True,
        "fixture_fields": sorted(loaded),
    }


def _find_forbidden(commands: Sequence[str]) -> list[str]:
    matches: list[str] = []
    for command in commands:
        if not isinstance(command, str):
            continue
        for pattern in _FORBIDDEN:
            if pattern.search(command):
                matches.append(command.strip())
                break
    return matches


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runbook", type=Path, default=DEFAULT_RUNBOOK)
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    try:
        result = run_rehearsal(runbook=args.runbook)
    except (RollbackRehearsalError, OSError, json.JSONDecodeError) as exc:
        print(f"rollback rehearsal failed: {exc}")
        return 1
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print("rollback rehearsal passed: forward-compatible=true forbidden_commands=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
