"""P0-02 contract freeze: registry identity, lifecycle and serialization.

These tests freeze the framework-neutral audio-harness contracts so P0-03..
P0-14 can build against them in parallel. The closed vocabularies, the
kind->authority map, the lifecycle state machine and canonical serialization
are load-bearing product invariants (PRD-v1.5.0 sections 9-12, 27-29 and
01_ARCHITECTURE_DECISIONS.md A02-A08). Changing any assertion here is a
contract version bump, not a refactor.
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import pytest
from audio_harness import contracts as hc

UTC_STAMP = "2026-09-11T12:00:00+00:00"


def a_primitive(**overrides: object) -> hc.HarnessPrimitive:
    fields: dict[str, object] = {
        "primitive_id": "audio.source-inspection.technique.headroom-check",
        "kind": hc.PrimitiveKind.TECHNIQUE,
        "name": "Headroom check",
        "authority": hc.Authority.SUGGESTION,
        "risk_level": hc.RiskLevel.LOW,
        "status": hc.LifecycleStatus.PROPOSED,
        "goal": "Verify recording headroom before processing.",
        "created_at": UTC_STAMP,
        "updated_at": UTC_STAMP,
    }
    fields.update(overrides)
    return hc.HarnessPrimitive(**fields)  # type: ignore[arg-type]


# ---------------------------------------------------------------- vocabulary


def test_primitive_kind_vocabulary_is_frozen() -> None:
    assert {kind.value for kind in hc.PrimitiveKind} == {
        "workflow",
        "technique",
        "pattern",
        "decision_model",
        "constraint",
        "standard",
        "heuristic",
        "convention",
        "preference",
        "creative_exception",
        "validation",
        "checklist",
        "failure_mode",
        "remediation",
        "anti_pattern",
        "example",
    }


def test_authority_vocabulary_is_frozen() -> None:
    assert {authority.value for authority in hc.Authority} == {
        "hard",
        "conditional",
        "suggestion",
        "candidate",
        "context",
        "preference",
        "creative_exception",
        "procedural",
        "descriptive",
    }


def test_kind_authority_map_is_frozen() -> None:
    assert {k: sorted(v) for k, v in hc.KIND_ALLOWED_AUTHORITIES.items()} == {
        hc.PrimitiveKind.WORKFLOW: ["procedural"],
        hc.PrimitiveKind.TECHNIQUE: ["conditional", "suggestion"],
        hc.PrimitiveKind.PATTERN: ["candidate"],
        hc.PrimitiveKind.DECISION_MODEL: ["procedural"],
        hc.PrimitiveKind.CONSTRAINT: ["hard"],
        hc.PrimitiveKind.STANDARD: ["hard"],
        hc.PrimitiveKind.HEURISTIC: ["suggestion"],
        hc.PrimitiveKind.CONVENTION: ["context"],
        hc.PrimitiveKind.PREFERENCE: ["preference"],
        hc.PrimitiveKind.CREATIVE_EXCEPTION: ["creative_exception"],
        hc.PrimitiveKind.VALIDATION: ["procedural"],
        hc.PrimitiveKind.CHECKLIST: ["procedural"],
        hc.PrimitiveKind.FAILURE_MODE: ["descriptive"],
        hc.PrimitiveKind.REMEDIATION: ["suggestion"],
        hc.PrimitiveKind.ANTI_PATTERN: ["descriptive"],
        hc.PrimitiveKind.EXAMPLE: ["descriptive"],
    }


def test_soft_kinds_never_gain_rule_authority() -> None:
    """Pattern/Convention/Preference/CreativeException/Heuristic/Example are not
    Rules and can never auto-execute (PRD section 9, ADR hard invariant 8)."""
    soft = {
        hc.PrimitiveKind.PATTERN,
        hc.PrimitiveKind.CONVENTION,
        hc.PrimitiveKind.PREFERENCE,
        hc.PrimitiveKind.CREATIVE_EXCEPTION,
        hc.PrimitiveKind.HEURISTIC,
        hc.PrimitiveKind.EXAMPLE,
    }
    executable = {hc.Authority.HARD, hc.Authority.CONDITIONAL}
    for kind in soft:
        assert not hc.KIND_ALLOWED_AUTHORITIES[kind] & executable


def test_unknown_authority_for_kind_is_rejected() -> None:
    with pytest.raises(hc.ContractValidationError, match="authority"):
        a_primitive(
            primitive_id="audio.x.pattern.energy",
            kind=hc.PrimitiveKind.PATTERN,
            authority=hc.Authority.HARD,
        )


def test_pattern_cannot_bind_rules() -> None:
    """A Pattern may generate candidates; it must never carry enforceable rules."""
    with pytest.raises(hc.ContractValidationError, match="rule"):
        a_primitive(
            primitive_id="audio.x.pattern.energy",
            kind=hc.PrimitiveKind.PATTERN,
            authority=hc.Authority.CANDIDATE,
            rule_ids=("audio.qc.rule.true-peak",),
        )


def test_hard_authority_requires_a_bound_rule() -> None:
    with pytest.raises(hc.ContractValidationError, match="rule"):
        a_primitive(
            primitive_id="audio.delivery.standard.true-peak",
            kind=hc.PrimitiveKind.STANDARD,
            authority=hc.Authority.HARD,
        )


def test_unknown_primitive_kind_is_rejected() -> None:
    with pytest.raises(ValueError):
        a_primitive(kind="workflow2")  # type: ignore[arg-type]


# ----------------------------------------------------------------- lifecycle


def test_lifecycle_transitions_are_frozen() -> None:
    assert {k: sorted(v) for k, v in hc.ALLOWED_LIFECYCLE_TRANSITIONS.items()} == {
        hc.LifecycleStatus.DRAFT: ["proposed"],
        hc.LifecycleStatus.PROPOSED: ["deprecated", "reviewed"],
        hc.LifecycleStatus.REVIEWED: ["deprecated", "validated"],
        hc.LifecycleStatus.VALIDATED: ["deprecated", "shadow"],
        hc.LifecycleStatus.SHADOW: ["active", "deprecated"],
        hc.LifecycleStatus.ACTIVE: ["deprecated"],
        hc.LifecycleStatus.DEPRECATED: [],
    }


def test_proposal_cannot_become_active_directly() -> None:
    """ACTIVE is reachable only from SHADOW (hard invariant 1)."""
    assert hc.LifecycleStatus.ACTIVE in hc.ALLOWED_LIFECYCLE_TRANSITIONS[hc.LifecycleStatus.SHADOW]
    for status in (
        hc.LifecycleStatus.DRAFT,
        hc.LifecycleStatus.PROPOSED,
        hc.LifecycleStatus.REVIEWED,
        hc.LifecycleStatus.VALIDATED,
    ):
        assert hc.LifecycleStatus.ACTIVE not in hc.ALLOWED_LIFECYCLE_TRANSITIONS[status]


def test_version_transition_rejects_illegal_jump_and_keeps_identity() -> None:
    version = hc.HarnessVersion(
        package_id="audio.source-inspection",
        version="0.1.0",
        status=hc.LifecycleStatus.PROPOSED,
        execution_mode=hc.ExecutionMode.ASSISTED,
        risk_level=hc.RiskLevel.LOW,
        primitive_ids=("audio.source-inspection.technique.headroom-check",),
        created_at=UTC_STAMP,
        created_by="author",
    )
    with pytest.raises(hc.LifecycleViolation):
        version.transition(hc.LifecycleStatus.ACTIVE, at=UTC_STAMP)
    promoted = version.transition(hc.LifecycleStatus.REVIEWED, at=UTC_STAMP)
    assert promoted.status is hc.LifecycleStatus.REVIEWED
    assert promoted.version_id == version.version_id == "audio.source-inspection@0.1.0"
    assert version.status is hc.LifecycleStatus.PROPOSED  # original untouched
    assert promoted.version_id == version.version_id == "audio.source-inspection@0.1.0"


# ------------------------------------------------------- execution and alias


def test_execution_mode_vocabulary_and_default() -> None:
    assert {mode.value for mode in hc.ExecutionMode} == {
        "advisory",
        "assisted",
        "auto_with_gates",
        "rule_automated",
    }
    assert hc.DEFAULT_EXECUTION_MODE is hc.ExecutionMode.ASSISTED


def test_alias_vocabulary_is_frozen() -> None:
    assert {alias.value for alias in hc.AliasKind} == {"active", "shadow", "candidate"}


# ------------------------------------------------------- registry roundtrips


def a_version(**overrides: object) -> hc.HarnessVersion:
    fields: dict[str, object] = {
        "package_id": "audio.source-inspection",
        "version": "0.1.0",
        "status": hc.LifecycleStatus.PROPOSED,
        "execution_mode": hc.ExecutionMode.ASSISTED,
        "risk_level": hc.RiskLevel.LOW,
        "primitive_ids": ("audio.source-inspection.technique.headroom-check",),
        "created_at": UTC_STAMP,
        "created_by": "author",
    }
    fields.update(overrides)
    return hc.HarnessVersion(**fields)  # type: ignore[arg-type]


def a_package() -> hc.HarnessPackage:
    return hc.HarnessPackage(
        package_id="audio.source-inspection",
        display_name="Source Inspection",
        description="Recording source quality inspection.",
        depends_on=(),
        created_at=UTC_STAMP,
        updated_at=UTC_STAMP,
    )


def an_alias() -> hc.HarnessAlias:
    return hc.HarnessAlias(
        package_id="audio.source-inspection",
        alias=hc.AliasKind.ACTIVE,
        version_id="audio.source-inspection@0.1.0",
        updated_at=UTC_STAMP,
        updated_by="release-manager",
    )


@pytest.mark.parametrize(
    "record",
    [a_package(), a_version(), an_alias(), a_primitive()],
    ids=["package", "version", "alias", "primitive"],
)
def test_contract_records_roundtrip(record: object) -> None:
    payload = hc.to_payload(record)
    rebuilt = hc.from_payload(record.__class__, payload)  # type: ignore[arg-type]
    assert rebuilt == record
    assert hc.to_payload(rebuilt) == payload


def test_payloads_are_deeply_immutable_json() -> None:
    payload = hc.to_payload(a_primitive())
    assert isinstance(payload, dict)
    with pytest.raises(hc.CanonicalizationError):
        hc.assert_canonical_data({**payload, "bad": {1, 2}})


def test_unknown_schema_version_is_rejected() -> None:
    payload = hc.to_payload(a_primitive())
    payload["schema"] = "apx.harness.primitive/v2"
    with pytest.raises(hc.SchemaVersionError):
        hc.from_payload(hc.HarnessPrimitive, payload)


def test_unknown_top_level_field_is_rejected() -> None:
    payload = hc.to_payload(a_primitive())
    payload["notes"] = "sneaked-in authoring state"
    with pytest.raises(hc.ContractValidationError):
        hc.from_payload(hc.HarnessPrimitive, payload)


def test_resolved_primitive_drops_authoring_state() -> None:
    authoring_fields = {f.name for f in dataclasses.fields(hc.HarnessPrimitive)}
    resolved_fields = {f.name for f in dataclasses.fields(hc.ResolvedPrimitive)}
    assert {"notes", "review", "confidence", "status"} <= authoring_fields
    assert resolved_fields.isdisjoint({"notes", "review", "confidence", "status"})


# --------------------------------------------------------------- serialization


def test_canonical_serialization_is_key_order_independent() -> None:
    a = {"b": 1, "a": {"y": 2, "x": [3, 4]}}
    b = {"a": {"x": [3, 4], "y": 2}, "b": 1}
    assert hc.canonical_json_bytes(a) == hc.canonical_json_bytes(b)
    assert hc.content_hash(a) == hc.content_hash(b)


def test_known_answer_content_hash() -> None:
    """Known-answer pin for the canonical encoder: identical content must hash
    identically across packages (mirrors media_core.canonical_data)."""
    assert (
        hc.content_hash({"kind": "workflow", "name": "source-inspection"})
        == "8d109843952312c5f6cecc28423cf9b3ee0a9a700ce3c61ade56ad6090b2ed41"
    )
    assert len(hc.content_hash({"a": 1})) == 64


def test_canonicalization_rejects_non_json_values() -> None:
    for bad in ({1, 2}, math.nan, math.inf, Decimal_or_sentinel(), {"k": Decimal_or_sentinel()}):
        with pytest.raises(hc.CanonicalizationError):
            hc.assert_canonical_data(bad)


def Decimal_or_sentinel() -> object:  # noqa: N802 - local helper for the test above
    from decimal import Decimal

    return Decimal("1.5")


def test_canonicalization_rejects_non_string_keys() -> None:
    with pytest.raises(hc.CanonicalizationError):
        hc.assert_canonical_data({1: "x"})


# ------------------------------------------------------------------- snapshot


def a_snapshot(**overrides: object) -> hc.HarnessSnapshot:
    resolved = hc.ResolvedPrimitive(
        primitive_id="audio.source-inspection.technique.headroom-check",
        kind=hc.PrimitiveKind.TECHNIQUE,
        name="Headroom check",
        authority=hc.Authority.SUGGESTION,
        risk_level=hc.RiskLevel.LOW,
        goal="Verify recording headroom before processing.",
        provenance_refs=(
            hc.SourceRef(ref="cairn:assertion/42@v3", kind=hc.SourceKind.EXPERT_NOTE),
        ),
    )
    fields: dict[str, object] = {
        "snapshot_id": "hsnap-0f61ea2c5b3d4e7a",
        "package_id": "audio.source-inspection",
        "version_id": "audio.source-inspection@0.1.0",
        "compiler_version": "audio-harness/0.1.0",
        "compiled_at": UTC_STAMP,
        "primitives": (resolved,),
        "rules": (),
        "required_tools": (),
        "provenance_refs": (),
    }
    fields.update(overrides)
    return hc.HarnessSnapshot(**fields)  # type: ignore[arg-type]


def test_snapshot_content_hash_is_verifiable_and_stable() -> None:
    snapshot = a_snapshot()
    assert snapshot.verify_integrity()
    payload = hc.to_payload(snapshot)
    rebuilt = hc.from_payload(hc.HarnessSnapshot, payload)
    assert rebuilt == snapshot
    assert rebuilt.verify_integrity()
    other_time = {**payload, "compiled_at": "2027-01-01T00:00:00+00:00"}
    assert hc.content_hash(other_time) != hc.content_hash(payload)


def test_snapshot_detects_tampering() -> None:
    payload = hc.to_payload(a_snapshot())
    payload["primitives"][0]["name"] = "Tampered"
    tampered = hc.from_payload(hc.HarnessSnapshot, payload)
    assert not tampered.verify_integrity()


def test_snapshot_is_frozen_dataclass() -> None:
    snapshot = a_snapshot()
    with pytest.raises(dataclasses.FrozenInstanceError):
        snapshot.snapshot_id = "hsnap-ffffffffffffffff"  # type: ignore[misc]


# ------------------------------------------------------------------- schemas


def test_schema_identity_strings_are_frozen() -> None:
    assert hc.CONTRACTS_VERSION == "1"
    assert hc.SCHEMA_PACKAGE == "apx.harness.package/v1"
    assert hc.SCHEMA_VERSION == "apx.harness.version/v1"
    assert hc.SCHEMA_ALIAS == "apx.harness.alias/v1"
    assert hc.SCHEMA_SNAPSHOT == "apx.harness.snapshot/v1"
    assert hc.SCHEMA_PRIMITIVE == "apx.harness.primitive/v1"
    assert hc.SCHEMA_RESOLVED_PRIMITIVE == "apx.harness.resolved-primitive/v1"
    assert hc.SCHEMA_RULE == "apx.harness.rule/v1"
    assert hc.SCHEMA_FORMSPEC == "apx.harness.formspec/v1"
    assert hc.SCHEMA_OPERATION_EVIDENCE == "apx.harness.operation-evidence/v1"


def test_every_contract_payload_has_a_json_schema() -> None:
    for schema_id, schema in hc.CONTRACT_SCHEMAS.items():
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["$id"] == f"https://audio-platform.dev/schemas/harness/{schema_id}/v1.json"
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False


def test_contract_schemas_cover_payload_properties() -> None:
    examples: dict[str, object] = {
        "package": a_package(),
        "version": a_version(),
        "alias": an_alias(),
        "primitive": a_primitive(),
        "snapshot": a_snapshot(),
    }
    for name, record in examples.items():
        schema = hc.CONTRACT_SCHEMAS[name]
        payload = hc.to_payload(record)
        unknown = set(payload) - set(schema["properties"])
        missing = set(schema["required"]) - set(payload)
        assert not unknown, f"{name}: payload keys not covered by schema: {sorted(unknown)}"
        assert not missing, f"{name}: schema requires keys missing from payload: {sorted(missing)}"


def test_harness_package_declares_no_dependencies() -> None:
    """Framework-neutrality is also a packaging fact (boundary map enforces imports)."""
    root = Path(__file__).resolve().parents[1]
    text = (root / "packages" / "audio-harness" / "pyproject.toml").read_text(encoding="utf-8")
    assert "dependencies = []" in text


# -------------------------------------------------- risk and applicability


def test_risk_level_vocabulary_is_frozen() -> None:
    assert {level.value for level in hc.RiskLevel} == {"low", "medium", "high"}


def an_applicability(**overrides: object) -> hc.Applicability:
    fields: dict[str, object] = {
        "task_kinds": ("source_inspection",),
        "scopes": ("recording",),
        "asset_types": ("wav",),
        "required_capabilities": ("playback",),
        "preconditions": ("asset.imported",),
    }
    fields.update(overrides)
    return hc.Applicability(**fields)  # type: ignore[arg-type]


def test_applicability_roundtrip_and_schema_identity() -> None:
    applicability = an_applicability()
    payload = hc.to_payload(applicability)
    assert payload["schema"] == hc.SCHEMA_APPLICABILITY
    assert hc.from_payload(hc.Applicability, payload) == applicability


def test_empty_applicability_is_valid_and_all_facets_are_frozen() -> None:
    empty = hc.Applicability()
    assert empty.task_kinds == ()
    assert set(hc.to_payload(empty)) == {
        "schema",
        "task_kinds",
        "scopes",
        "asset_types",
        "required_capabilities",
        "preconditions",
    }


def test_applicability_rejects_bad_tokens_and_duplicates() -> None:
    with pytest.raises(hc.ContractValidationError, match="task_kinds"):
        an_applicability(task_kinds=("Vocal",))  # uppercase not an identifier
    with pytest.raises(hc.ContractValidationError, match="duplicates"):
        an_applicability(scopes=("mix", "mix"))


# ------------------------------------------------ authoring/runtime split


def test_authoring_state_never_travels_in_the_contract_payload() -> None:
    prim = a_primitive(
        notes="authoring note",
        confidence=0.9,
        review=hc.ReviewMetadata(
            reviewer="engineer",
            decision=hc.ReviewDecision.APPROVED,
            reviewed_at=UTC_STAMP,
        ),
    )
    payload = hc.to_payload(prim)
    assert {"notes", "review", "confidence"}.isdisjoint(payload)
    with pytest.raises(hc.ContractValidationError, match="authoring"):
        hc.from_payload(hc.HarnessPrimitive, {**payload, "notes": "smuggled"})


def test_resolved_primitive_has_no_rule_free_executable_authority() -> None:
    with pytest.raises(hc.ContractValidationError, match="rule"):
        hc.ResolvedPrimitive(
            primitive_id="audio.delivery.standard.true-peak",
            kind=hc.PrimitiveKind.STANDARD,
            name="True peak",
            authority=hc.Authority.HARD,
            risk_level=hc.RiskLevel.HIGH,
            goal="Delivery true-peak limit.",
        )


def test_snapshot_rejects_duplicate_primitives_and_foreign_version() -> None:
    with pytest.raises(hc.ContractValidationError, match="duplicate"):
        a_snapshot(primitives=(a_snapshot().primitives[0],) * 2)
    with pytest.raises(hc.ContractValidationError, match="pin a version"):
        a_snapshot(version_id="audio.other@0.1.0")
