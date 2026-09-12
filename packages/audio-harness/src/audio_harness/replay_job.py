"""Framework-neutral helpers for durable Harness replay jobs.

This module deliberately contains only payload validation and deterministic
report-file serialization. Application/worker packages own job claiming and
state transitions; this keeps the replay contract reusable without creating
cross-app imports.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .aliasing import HarnessPin
from .contracts import ContractValidationError
from .replay import (
    REPLAY_CASES_SCHEMA,
    ReplayCase,
    ReplayRunReport,
    ReplayRunSpec,
    canonical_report_bytes,
    load_case_set,
)

REPLAY_JOB_KIND = "harness.replay"

_PIN_FIELDS: tuple[str, ...] = (
    "package_id",
    "alias",
    "alias_revision",
    "version_id",
    "snapshot_id",
    "content_hash",
    "execution_mode",
    "risk_level",
    "resolved_at",
)
_ALLOWED_KEYS: frozenset[str] = frozenset(
    {"package_id", "replay_id", "baseline_pin", "candidate_pin", "cases"}
)


class ReplayJobError(ValueError):
    """A deterministic replay payload violation; retrying cannot fix it."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ReplayJobRequest:
    replay_id: str
    spec: ReplayRunSpec


def _a_pin(payload: Mapping[str, Any], which: str) -> HarnessPin:
    data = payload.get(f"{which}_pin")
    if not isinstance(data, Mapping):
        raise ReplayJobError(
            "invalid_replay_payload", f"{which}_pin must be a mapping of HarnessPin fields"
        )
    unknown = set(data) - set(_PIN_FIELDS)
    if unknown:
        raise ReplayJobError(
            "invalid_replay_payload", f"{which}_pin has unknown field(s) {sorted(unknown)}"
        )
    missing = [name for name in _PIN_FIELDS if name not in data]
    if missing:
        raise ReplayJobError(
            "invalid_replay_payload", f"{which}_pin is missing field(s) {sorted(missing)}"
        )
    try:
        return HarnessPin(**{name: data[name] for name in _PIN_FIELDS})
    except ContractValidationError as exc:
        raise ReplayJobError(
            "invalid_replay_payload", f"{which}_pin is not a valid pin: {exc}"
        ) from exc


def parse_replay_job(
    payload: Mapping[str, Any], *, default_replay_id: str | None = None
) -> ReplayJobRequest:
    if not isinstance(payload, Mapping):
        raise ReplayJobError("invalid_replay_payload", "job payload must be a mapping")
    unknown = set(payload) - _ALLOWED_KEYS
    if unknown:
        raise ReplayJobError(
            "invalid_replay_payload", f"job payload has unknown field(s) {sorted(unknown)}"
        )
    package_id = payload.get("package_id")
    replay_id = payload.get("replay_id", default_replay_id)
    if not isinstance(replay_id, str) or not replay_id:
        raise ReplayJobError(
            "invalid_replay_payload", "replay_id is required when no default replay id is given"
        )
    try:
        cases: tuple[ReplayCase, ...] = load_case_set(
            {"schema": REPLAY_CASES_SCHEMA, "package_id": package_id, "cases": payload.get("cases")}
        )
        spec = ReplayRunSpec(
            replay_id=replay_id,
            package_id=package_id,  # type: ignore[arg-type]
            baseline=_a_pin(payload, "baseline"),
            candidate=_a_pin(payload, "candidate"),
            cases=cases,
        )
    except ReplayJobError:
        raise
    except ContractValidationError as exc:
        raise ReplayJobError("invalid_replay_payload", str(exc)) from exc
    return ReplayJobRequest(replay_id=replay_id, spec=spec)


def write_replay_report(report_root: Path, report: ReplayRunReport) -> Path:
    """Atomically write deterministic replay bytes under ``replay_id``."""
    report_root.mkdir(parents=True, exist_ok=True)
    target = report_root / f"{report.replay_id}.json"
    staging = target.with_name(f".{report.replay_id}.json.tmp")
    staging.write_bytes(canonical_report_bytes(report))
    os.replace(staging, target)
    return target


__all__ = [
    "REPLAY_JOB_KIND",
    "ReplayJobError",
    "ReplayJobRequest",
    "parse_replay_job",
    "write_replay_report",
]
