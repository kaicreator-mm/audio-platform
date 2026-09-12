"""Evidence: a claim that something was actually measured.

The scaffold had four places where a claim of validation was a free-form string
anyone could type:

    GatePass.eval_run_id                 "run-1"
    ProviderBinding.benchmark_evidence
    Calibration.source_evidence
    DiagnosticPolicy.source_evidence
    GenerationCapabilities.verified_by_spike

ADR-0006 says a checkpoint chosen without a benchmark reference is an opinion --
and then let that reference be any string at all. The same shape appeared four
times, so it gets one type.

Evidence cannot make fabrication impossible in a dynamic language. What it does
is make the claim **auditable**: both `run_hash` and `result_hash` are derived
from the raw observations and complete gate result, so a reviewer can detect a
changed run or result by recomputing them. The supported product factory is
`eval_harness.EvalRun.as_evidence`; a result-only object is insufficient.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from .canonical_data import content_hash
from .references import durable_reference

_SHA256 = re.compile(r"[0-9a-f]{64}").fullmatch
EVIDENCE_SCHEMA = "apx.evidence/v1"


class MissingEvidence(RuntimeError):
    """An action requiring measured validation was attempted without it."""


@dataclass(frozen=True, slots=True)
class EvidenceRequirement:
    """The exact experiment result allowed to authorize a capability."""

    spec_id: str
    spec_hash: str
    candidate: str

    def __post_init__(self) -> None:
        for name in ("spec_id", "candidate"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(
                    f"EvidenceRequirement.{name} must be a non-empty string without "
                    "surrounding whitespace"
                )
        if not isinstance(self.spec_hash, str) or _SHA256(self.spec_hash) is None:
            raise ValueError("EvidenceRequirement.spec_hash must be a lowercase SHA-256 hash")

    def require(self, evidence: Evidence | None, context: str) -> Evidence:
        """Require passed Evidence matching the whole authorization tuple."""
        actual = require_evidence(evidence, context)
        mismatches = [
            f"{name}={getattr(actual, name)!r} (required {expected!r})"
            for name, expected in (
                ("spec_id", self.spec_id),
                ("spec_hash", self.spec_hash),
                ("candidate", self.candidate),
            )
            if getattr(actual, name) != expected
        ]
        if mismatches:
            raise MissingEvidence(
                f"{context}: evidence {actual.run_id!r} does not satisfy the exact "
                f"requirement: {', '.join(mismatches)}"
            )
        return actual


@dataclass(frozen=True, slots=True)
class Evidence:
    schema: str
    spec_id: str
    spec_hash: str
    run_id: str
    candidate: str
    dataset_hash: str
    run_ref: str
    run_hash: str
    result_hash: str
    passed: bool
    recorded_at: str

    def __post_init__(self) -> None:
        if self.schema != EVIDENCE_SCHEMA:
            raise ValueError(f"unsupported Evidence schema {self.schema!r}")
        for name in (
            "spec_id",
            "spec_hash",
            "run_id",
            "candidate",
            "run_ref",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(f"Evidence.{name} must not be empty")
        for name in ("spec_hash", "dataset_hash", "run_hash", "result_hash"):
            value = getattr(self, name)
            if not isinstance(value, str) or _SHA256(value) is None:
                raise ValueError(f"Evidence.{name} must be a lowercase SHA-256 hash")
        durable_reference(self.run_ref, "Evidence.run_ref")
        if type(self.passed) is not bool:
            raise ValueError("Evidence.passed must be a boolean")
        if not isinstance(self.recorded_at, str):
            raise ValueError("Evidence.recorded_at must be an offset-aware ISO-8601 string")
        try:
            recorded_at = datetime.fromisoformat(self.recorded_at)
        except ValueError as exc:
            raise ValueError(
                "Evidence.recorded_at must be an offset-aware ISO-8601 string"
            ) from exc
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("Evidence.recorded_at must include a UTC offset")

    @staticmethod
    def _require_payload_identity(
        payload: object, payload_name: str, expected: Mapping[str, object]
    ) -> None:
        if not isinstance(payload, Mapping):
            raise ValueError(f"{payload_name} must be a mapping with Evidence identity fields")
        for field_name, expected_value in expected.items():
            if payload.get(field_name) != expected_value:
                raise ValueError(
                    f"{payload_name}.{field_name} does not match Evidence "
                    f"({payload.get(field_name)!r} != {expected_value!r})"
                )

    @classmethod
    def build(
        cls,
        spec_id: str,
        spec_hash: str,
        run_id: str,
        candidate: str,
        dataset_hash: str,
        results: object,
        passed: bool,
        *,
        run_ref: str,
        run_payload: object,
    ) -> Evidence:
        cls._require_payload_identity(
            run_payload,
            "run_payload",
            {
                "spec_id": spec_id,
                "spec_hash": spec_hash,
                "run_id": run_id,
                "candidate": candidate,
                "dataset_hash": dataset_hash,
            },
        )
        cls._require_payload_identity(
            results,
            "results",
            {
                "spec_id": spec_id,
                "spec_hash": spec_hash,
                "candidate": candidate,
                "passed": passed,
            },
        )
        return cls(
            schema=EVIDENCE_SCHEMA,
            spec_id=spec_id,
            spec_hash=spec_hash,
            run_id=run_id,
            candidate=candidate,
            dataset_hash=dataset_hash,
            run_ref=run_ref,
            run_hash=content_hash(run_payload),
            result_hash=content_hash(results),
            passed=passed,
            recorded_at=datetime.now(UTC).isoformat(),
        )

    def verify(self, run_payload: object, results: object) -> bool:
        """Recompute both hashes and their duplicated claim identities."""
        try:
            self._require_payload_identity(
                run_payload,
                "run_payload",
                {
                    "spec_id": self.spec_id,
                    "spec_hash": self.spec_hash,
                    "run_id": self.run_id,
                    "candidate": self.candidate,
                    "dataset_hash": self.dataset_hash,
                },
            )
            self._require_payload_identity(
                results,
                "results",
                {
                    "spec_id": self.spec_id,
                    "spec_hash": self.spec_hash,
                    "candidate": self.candidate,
                    "passed": self.passed,
                },
            )
            return self.run_hash == content_hash(run_payload) and self.result_hash == content_hash(
                results
            )
        except (TypeError, ValueError):
            return False

    def require_passed(self, context: str) -> Evidence:
        if not self.passed:
            raise MissingEvidence(
                f"{context}: evidence {self.run_id} for {self.spec_id} records a FAILED run"
            )
        return self


def require_evidence(evidence: Evidence | None, context: str) -> Evidence:
    if evidence is None:
        raise MissingEvidence(
            f"{context}: no evidence supplied. A capability claim must cite a "
            f"gate result, not a string."
        )
    return evidence.require_passed(context)
