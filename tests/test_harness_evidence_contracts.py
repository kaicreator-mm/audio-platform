"""P0-02 contract freeze: Harness operation evidence DTO (L2 section 6).

Every Harness-driven operation must be able to answer which snapshot it ran
under, what was observed/decided/executed/validated and who overrode what
(EVID-01). The DTO is frozen here; persistence/read models (P0-09/P0-14) map
onto it. Changing any assertion is a contract version bump (ADR-0033).
"""

from __future__ import annotations

import pytest
from audio_harness import contracts as hc

UTC_STAMP = "2026-09-11T12:00:00+00:00"


def an_evidence(**overrides: object) -> hc.OperationEvidence:
    fields: dict[str, object] = {
        "operation_id": "audioop-2026-09-11-0001",
        "trace_id": "trace-7f3a",
        "harness_snapshot_id": "hsnap-0f61ea2c5b3d4e7a",
        "outcome": hc.EvidenceOutcome.COMPLETED,
        "created_at": UTC_STAMP,
        "observations": ({"measurement": "true_peak_dbtp", "value": -1.4},),
        "decisions": ({"made_by": "rule", "rule_id": "audio.delivery.rule.true-peak"},),
        "tool_calls": ({"tool": "limiter.apply", "params": {"ceiling_dbtp": -1.0}},),
        "validations": ({"validation_id": "audio.delivery-qc.validation.true-peak"},),
        "human_overrides": (),
        "ai_runtime_operation_id": "ai-op-42",
    }
    fields.update(overrides)
    return hc.OperationEvidence(**fields)  # type: ignore[arg-type]


def test_outcome_vocabulary_is_frozen() -> None:
    assert {o.value for o in hc.EvidenceOutcome} == {
        "completed",
        "iterated",
        "escalated",
        "failed",
        "cancelled",
    }


def test_evidence_sections_are_frozen_and_always_in_the_payload() -> None:
    assert hc.EVIDENCE_SECTIONS == (
        "inputs",
        "observations",
        "decisions",
        "tool_calls",
        "outputs",
        "validations",
        "human_overrides",
    )
    minimal = an_evidence(
        observations=(),
        decisions=(),
        tool_calls=(),
        validations=(),
        ai_runtime_operation_id=None,
    )
    assert set(hc.to_payload(minimal)) == {
        "schema",
        "operation_id",
        "trace_id",
        "harness_snapshot_id",
        "outcome",
        "created_at",
        *hc.EVIDENCE_SECTIONS,
        "ai_runtime_operation_id",
    }


def test_evidence_roundtrip_and_schema_identity() -> None:
    evidence = an_evidence()
    payload = hc.to_payload(evidence)
    assert payload["schema"] == hc.SCHEMA_OPERATION_EVIDENCE
    rebuilt = hc.from_payload(hc.OperationEvidence, payload)
    assert rebuilt == evidence
    assert hc.content_hash(hc.to_payload(rebuilt)) == hc.content_hash(payload)


def test_evidence_requires_a_pinned_snapshot() -> None:
    with pytest.raises(hc.ContractValidationError, match="operation_id"):
        an_evidence(operation_id="AudioOp 1")  # not an identifier
    with pytest.raises(hc.ContractValidationError, match="non-empty"):
        an_evidence(trace_id="")


def test_section_entries_must_be_canonical_mappings() -> None:
    with pytest.raises(hc.ContractValidationError, match="must be a mapping"):
        an_evidence(outputs=("not-a-mapping",))
    with pytest.raises(hc.CanonicalizationError):
        an_evidence(inputs=({"bad": {1, 2}},))
    with pytest.raises(hc.ContractValidationError, match="must be a sequence"):
        an_evidence(decisions="retrospectively written")


def test_unknown_fields_and_schema_versions_are_rejected() -> None:
    payload = hc.to_payload(an_evidence())
    with pytest.raises(hc.SchemaVersionError):
        hc.from_payload(
            hc.OperationEvidence, {**payload, "schema": "apx.harness.operation-evidence/v2"}
        )
    with pytest.raises(hc.ContractValidationError):
        hc.from_payload(hc.OperationEvidence, {**payload, "prompt": "you are..."})
