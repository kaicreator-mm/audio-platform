"""Validate the internal-app gate registry without exposing evidence contents.

The checker is intentionally dependency-free so it can run before the FastAPI,
SQLAlchemy, worker, or frontend packages exist.  Registry shape errors are exit
2; blocked and pending gates are exit 4 and 3 respectively; accepted gates with
missing, stale, or malformed evidence are exit 5.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_SCHEMA = "audio-platform.internal-app-gates/v1"
DECISION_SCHEMA = "audio-platform.internal-app-decision/v1"
HUMAN_SCHEMA = "audio-platform.human-evidence-gate/v1"
SEAWEED_SCHEMA = "audio-platform.seaweedfs-capabilities/v1"
GATE_ID = re.compile(r"^(?:HCD-\d{2}|HUMAN-(?:[A-Z0-9]+-)?\d{2})$")
HASH = re.compile(r"^[0-9a-f]{64}$")
PLACEHOLDER = re.compile(r"(?i)\b(?:TBD|TODO)\b|<[^>]+>")
TASK_RESULT = re.compile(r"^docs/exec-plans/results/0003/(LUN-[A-Z0-9-]+)\.md$")
REQUIRED_FIELDS = {
    "id",
    "status",
    "contract_complete",
    "owner",
    "evidence",
    "artifact_schema",
    "accepted_by",
    "accepted_at",
    "decision_ref",
    "evidence_sha256",
    "required_inputs",
}
DECISION_SECTIONS = (
    "Exact values",
    "Interfaces and states",
    "Errors and failure policy",
    "Persistence and transaction owner",
    "Exact files and commands",
    "Acceptance fixtures",
    "Compatibility and migration",
    "Excluded choices",
)
HUMAN_SECTIONS = (
    "Evidence inputs",
    "Observed results",
    "Binding",
    "Rights or authority",
    "Unresolved limitations",
)


class RegistryError(ValueError):
    """The registry or command arguments are not schema-valid."""


class EvidenceError(ValueError):
    """An accepted gate cannot be proven by its evidence."""


def _relative_path(value: object, *, require_exists: bool = False) -> Path:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise EvidenceError("invalid path")
    candidate = Path(value)
    if candidate.is_absolute():
        raise EvidenceError("absolute path")
    try:
        resolved = (ROOT / candidate).resolve()
        resolved.relative_to(ROOT.resolve())
    except (OSError, ValueError) as exc:
        raise EvidenceError("path escapes repository") from exc
    if require_exists and not resolved.exists():
        raise EvidenceError("required path is missing")
    return resolved


def _load_registry(path_value: str) -> tuple[dict[str, Any], Path]:
    try:
        path = _relative_path(path_value, require_exists=True)
        raw = path.read_bytes()
        value = tomllib.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, EvidenceError) as exc:
        raise RegistryError("invalid registry") from exc
    if set(value) != {"schema", "plan", "gates"}:
        raise RegistryError("invalid registry top-level fields")
    if value["schema"] != REGISTRY_SCHEMA or not isinstance(value["plan"], str):
        raise RegistryError("invalid registry schema")
    gates = value["gates"]
    if not isinstance(gates, list) or not gates:
        raise RegistryError("registry has no gates")
    seen: set[str] = set()
    for gate in gates:
        if not isinstance(gate, dict) or set(gate) != REQUIRED_FIELDS:
            raise RegistryError("invalid gate fields")
        gate_id = gate["id"]
        if not isinstance(gate_id, str) or not GATE_ID.fullmatch(gate_id) or gate_id in seen:
            raise RegistryError("invalid or duplicate gate id")
        seen.add(gate_id)
        if gate["status"] not in {"pending", "accepted", "blocked"}:
            raise RegistryError("invalid gate status")
        if not isinstance(gate["contract_complete"], bool):
            raise RegistryError("invalid contract_complete")
        if gate["contract_complete"] is not (gate["status"] == "accepted"):
            raise RegistryError("contract_complete does not match status")
        if not isinstance(gate["owner"], str) or not gate["owner"].strip():
            raise RegistryError("invalid owner")
        if not isinstance(gate["evidence"], str) or not gate["evidence"]:
            raise RegistryError("invalid evidence path")
        if not isinstance(gate["artifact_schema"], str) or not gate["artifact_schema"]:
            raise RegistryError("invalid artifact schema")
        if not isinstance(gate["required_inputs"], list) or not all(
            isinstance(item, str) and item for item in gate["required_inputs"]
        ):
            raise RegistryError("invalid required_inputs")
        accepted = gate["status"] == "accepted"
        accepted_fields = ("accepted_by", "accepted_at", "decision_ref", "evidence_sha256")
        for field in accepted_fields:
            if not isinstance(gate[field], str):
                raise RegistryError("invalid acceptance field")
            if not accepted and gate[field] != "":
                raise RegistryError("pending/blocked acceptance field is not empty")
    return value, path


def _parse_metadata(text: str) -> dict[str, str]:
    lines = text.splitlines()
    names = (
        ("Schema", "schema"),
        ("Gate", "gate"),
        ("Status", "status"),
        ("Accepted by", "accepted_by"),
        ("Accepted at", "accepted_at"),
        ("Decision reference", "decision_ref"),
    )
    if len(lines) < len(names):
        raise EvidenceError("evidence metadata is incomplete")
    metadata: dict[str, str] = {}
    for line, (label, key) in zip(lines[: len(names)], names, strict=True):
        prefix = f"{label}: "
        if not line.startswith(prefix) or not line[len(prefix) :].strip():
            raise EvidenceError("evidence metadata is malformed")
        metadata[key] = line[len(prefix) :]
    return metadata


def _section_body(text: str, heading: str) -> str:
    match = re.search(
        rf"(?ms)^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)",
        text,
    )
    if match is None or not match.group(1).strip():
        raise EvidenceError("required evidence section is empty or missing")
    return match.group(1).strip()


def _reject_placeholders(text: str) -> None:
    if PLACEHOLDER.search(text):
        raise EvidenceError("evidence contains a placeholder")


def _validate_markdown_evidence(gate: dict[str, Any], text: str) -> None:
    metadata = _parse_metadata(text)
    if metadata["schema"] != gate["artifact_schema"]:
        raise EvidenceError("artifact schema mismatch")
    if metadata["gate"] != gate["id"] or metadata["status"] != "accepted":
        raise EvidenceError("artifact metadata does not describe an accepted gate")
    if metadata["accepted_by"] != gate["accepted_by"]:
        raise EvidenceError("accepted_by mismatch")
    if metadata["accepted_at"] != gate["accepted_at"]:
        raise EvidenceError("accepted_at mismatch")
    if metadata["decision_ref"] != gate["decision_ref"]:
        raise EvidenceError("decision_ref mismatch")
    try:
        timestamp = datetime.fromisoformat(metadata["accepted_at"])
    except ValueError as exc:
        raise EvidenceError("accepted_at is not RFC 3339") from exc
    if timestamp.utcoffset() is None:
        raise EvidenceError("accepted_at has no UTC offset")
    sections = DECISION_SECTIONS if gate["artifact_schema"] == DECISION_SCHEMA else HUMAN_SECTIONS
    for section in sections:
        _section_body(text, section)
    _reject_placeholders(text)


def _validate_seaweed_evidence(gate: dict[str, Any], raw: bytes) -> None:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EvidenceError("Seaweed evidence is not JSON") from exc
    if not isinstance(value, dict):
        raise EvidenceError("Seaweed evidence is not an object")
    required = {
        "schema",
        "gate",
        "observed_at",
        "observed_by",
        "endpoint_fingerprint",
        "server_version",
        "configuration_fingerprint",
        "capabilities",
        "cleanup",
    }
    if set(value) != required or value["schema"] != SEAWEED_SCHEMA or value["gate"] != gate["id"]:
        raise EvidenceError("Seaweed evidence fields or schema are invalid")
    capabilities = value["capabilities"]
    expected = {
        "metadata",
        "copy",
        "range",
        "presign_get",
        "presign_put",
        "multipart",
        "multipart_abort",
    }
    if not isinstance(capabilities, dict) or set(capabilities) != expected:
        raise EvidenceError("Seaweed capability set is incomplete")
    for entry in capabilities.values():
        if not isinstance(entry, dict) or set(entry) != {
            "status",
            "command",
            "exit_code",
            "evidence",
        }:
            raise EvidenceError("Seaweed capability entry is malformed")
        if entry["status"] not in {"passed", "failed", "unknown"}:
            raise EvidenceError("Seaweed capability status is invalid")
        if not isinstance(entry["command"], str) or not entry["command"]:
            raise EvidenceError("Seaweed capability command is empty")
        if not isinstance(entry["exit_code"], int):
            raise EvidenceError("Seaweed capability exit code is invalid")
        if not isinstance(entry["evidence"], str) or not entry["evidence"]:
            raise EvidenceError("Seaweed capability evidence is empty")
    if any(entry["status"] != "passed" for entry in capabilities.values()):
        raise EvidenceError("accepted Seaweed gate has an unpassed capability")
    if not isinstance(value["cleanup"], dict) or not value["cleanup"]:
        raise EvidenceError("Seaweed cleanup evidence is missing")
    if re.search(
        r"(?i)(?:secret|credential|bearer|access[_ -]?key|raw audio)", raw.decode("utf-8")
    ):
        raise EvidenceError("Seaweed evidence contains a secret-bearing field")


def _task_writers(plan_path: str) -> dict[str, set[str]]:
    try:
        plan = _relative_path(plan_path, require_exists=True)
        lines = plan.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError, EvidenceError) as exc:
        raise RegistryError("registry plan is missing") from exc
    result: dict[str, set[str]] = {}
    for line in lines:
        if not line.startswith("| LUN-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            raise RegistryError("registry plan table is malformed")
        task_id = cells[0]
        if not re.fullmatch(r"LUN-[A-Z0-9-]+", task_id):
            raise RegistryError("registry plan task id is malformed")
        for path in re.findall(r"`([^`]+)`", cells[3]):
            result.setdefault(path.replace("\\", "/"), set()).add(task_id)
    return result


def _result_is_complete(result_path: Path) -> bool:
    try:
        text = result_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if not re.search(r"(?m)^Status: complete\s*$", text):
        return False
    if not re.search(r"(?m)^- Targeted: .*?→ exit 0\s*$", text):
        return False
    full_checks = re.findall(
        r"(?m)^- Full check command \d+: .*?→ exit (\d+)(?: \([^\r\n()]*\))?\s*$",
        text,
    )
    if len(full_checks) != 5 or any(code != "0" for code in full_checks):
        return False
    return bool(re.search(r"(?m)^- Full-check aggregate: 0\s*$", text))


def _validate_required_input(path_value: str, writers: dict[str, set[str]]) -> None:
    path = _relative_path(path_value, require_exists=True)
    normalized = path.relative_to(ROOT.resolve()).as_posix()
    task_ids = writers.get(normalized, set())
    match = TASK_RESULT.fullmatch(normalized)
    if match:
        task_ids = {match.group(1)}
    for task_id in task_ids:
        result_path = ROOT / "docs/exec-plans/results/0003" / f"{task_id}.md"
        if not _result_is_complete(result_path):
            raise EvidenceError("required task result is incomplete")


def _validate_accepted_gate(
    gate: dict[str, Any], plan_path: str, writers: dict[str, set[str]]
) -> None:
    evidence_path = _relative_path(gate["evidence"], require_exists=True)
    raw = evidence_path.read_bytes()
    if not HASH.fullmatch(gate["evidence_sha256"]):
        raise EvidenceError("evidence_sha256 is malformed")
    if hashlib.sha256(raw).hexdigest() != gate["evidence_sha256"]:
        raise EvidenceError("evidence hash is stale")
    decision_ref = _relative_path(gate["decision_ref"], require_exists=True)
    if not decision_ref.is_file():
        raise EvidenceError("decision reference is not a file")
    if gate["artifact_schema"] == SEAWEED_SCHEMA:
        _validate_seaweed_evidence(gate, raw)
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EvidenceError("evidence is not UTF-8") from exc
        if gate["artifact_schema"] not in {DECISION_SCHEMA, HUMAN_SCHEMA}:
            raise EvidenceError("unknown artifact schema")
        _validate_markdown_evidence(gate, text)
    for required_input in gate["required_inputs"]:
        _validate_required_input(required_input, writers)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--require", action="append", required=True, dest="required")
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        registry, _ = _load_registry(args.registry)
        gates = {gate["id"]: gate for gate in registry["gates"]}
        requested = list(dict.fromkeys(args.required))
        if any(not isinstance(gate_id, str) or gate_id not in gates for gate_id in requested):
            raise RegistryError("unknown requested gate")
        writers = _task_writers(registry["plan"])
    except (RegistryError, SystemExit) as exc:
        if isinstance(exc, SystemExit):
            return int(exc.code) if isinstance(exc.code, int) else 2
        print("registry invalid")
        return 2

    blocked = [gate_id for gate_id in requested if gates[gate_id]["status"] == "blocked"]
    pending = [gate_id for gate_id in requested if gates[gate_id]["status"] == "pending"]
    invalid: list[str] = []
    if not blocked and not pending:
        for gate_id in requested:
            try:
                _validate_accepted_gate(gates[gate_id], registry["plan"], writers)
            except EvidenceError:
                invalid.append(gate_id)
    if blocked:
        for gate_id in blocked:
            print(f"{gate_id} blocked")
        return 4
    if pending:
        for gate_id in pending:
            print(f"{gate_id} pending")
        return 3
    if invalid:
        for gate_id in invalid:
            print(f"{gate_id} invalid_evidence")
        return 5
    for gate_id in requested:
        print(f"{gate_id} accepted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
