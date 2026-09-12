"""Transport validation models. Domain objects stay in the vertical service."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SongCreate(StrictModel):
    title: str = Field(min_length=1, max_length=300)


class UploadSessionCreate(StrictModel):
    song_id: str
    filename: str
    media_type: str
    size_bytes: int = Field(ge=0)
    content_hash: str = Field(min_length=64, max_length=64, pattern=r"[0-9a-f]{64}")
    multipart: bool = False


class UploadImport(StrictModel):
    upload_id: str
    completed_parts: list[dict[str, Any]] = Field(default_factory=list)


class AnalysisRequest(StrictModel):
    song_id: str
    input_version_id: str
    analyzer_kind: str = "media.metadata"
    parameters: dict[str, Any] = Field(default_factory=dict)


class GenerationRequest(StrictModel):
    song_id: str
    use_case: str = Field(min_length=1, max_length=200)
    provider_id: str = Field(min_length=1, max_length=100)
    model_id: str = Field(min_length=1, max_length=200)
    evidence_key: str = Field(min_length=1, max_length=300)
    parameters: dict[str, Any] = Field(default_factory=dict)


class QcSubmitRequest(StrictModel):
    version_id: str = Field(min_length=1, max_length=200)
    checks: dict[str, Any] = Field(min_length=1)


class PerformerTaskCreate(StrictModel):
    song_id: str = Field(min_length=1, max_length=200)
    performer_ref: str = Field(min_length=1, max_length=300)
    rights_evidence_ref: str = Field(min_length=1, max_length=2000)
    due_at: datetime | None = None


class PerformanceAssignment(StrictModel):
    source: str = Field(min_length=1, max_length=40)
    role: str = Field(min_length=1, max_length=120)
    start_sample: int | None = Field(default=None, ge=0)
    end_sample: int | None = Field(default=None, ge=0)
    rationale: str | None = Field(default=None, max_length=1000)


class PerformanceOrderCreate(StrictModel):
    version_id: str = Field(min_length=1, max_length=200)
    performer_task_id: str | None = Field(default=None, max_length=200)
    assignments: list[PerformanceAssignment] = Field(default_factory=list)
    clone_licence_id: str | None = Field(default=None, max_length=300)


class PerformanceOrderTransition(StrictModel):
    next_state: str = Field(min_length=1, max_length=40)
    expected_revision: int = Field(ge=0)


class CanonicalizationRequest(StrictModel):
    song_id: str
    input_version_id: str


class ReasonRequest(StrictModel):
    reason: str = Field(min_length=1, max_length=500)


class SelectVersionRequest(StrictModel):
    expected_song_revision: int = Field(ge=0)


class FinalizeRequest(StrictModel):
    expected_state: str = "draft"


class ExportRequest(StrictModel):
    asset_role: str = "audio.source"
    disposition: str = "inline"


class DiagnosisRequest(StrictModel):
    policy_id: str = Field(min_length=1, max_length=200)


class EvalRunCreate(StrictModel):
    spec_id: str
    spec_hash: str = Field(min_length=64, max_length=64, pattern=r"[0-9a-f]{64}")
    candidate: str
    dataset_hash: str = Field(min_length=64, max_length=64, pattern=r"[0-9a-f]{64}")


class EvalCloseRequest(StrictModel):
    expected_state: str = "open"


class RatingCreate(StrictModel):
    item_id: str
    metric_id: str
    value: Any


class OrphanInventory(StrictModel):
    schema_: str = Field(alias="schema")
    created_at: str
    grace_period_seconds: int = Field(gt=0)
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    inventory_sha256: str = Field(min_length=64, max_length=64, pattern=r"[0-9a-f]{64}")
    # The scan endpoint returns the append-only audit event alongside the
    # inventory.  Keep it optional so the exact scan response can be submitted
    # unchanged to the approval endpoint without weakening strict validation
    # of the signed inventory fields.
    audit_id: str | None = None


class CleanupApproval(StrictModel):
    schema_: str = Field(alias="schema")
    approval_id: str
    inventory_sha256: str = Field(min_length=64, max_length=64, pattern=r"[0-9a-f]{64}")
    approved_at: str
    expires_at: str
    approved_by: str
    candidate_set: list[list[str]] = Field(default_factory=list)
    # Approval responses carry the audit event id.  It is transport metadata,
    # not part of the approval binding, and is therefore optional when the
    # response is submitted unchanged to cleanup.
    audit_id: str | None = None


class OrphanApprovalRequest(StrictModel):
    inventory: OrphanInventory


class OrphanCleanupRequest(StrictModel):
    inventory: OrphanInventory
    approval: CleanupApproval | None = None
    dry_run: bool = True


class HarnessCompileRequest(StrictModel):
    """Authoring state for one compilation (P0-09).

    ``primitives`` / ``rules`` are frozen Harness contract payloads; the
    application binds them back to records with the frozen codec, so payload
    drift is rejected at the use-case boundary. ``snapshot_id`` /
    ``compiled_at`` / ``compiler_version`` are registry inputs and become part
    of the write-once snapshot identity.
    """

    snapshot_id: str = Field(min_length=1, max_length=200)
    primitives: list[dict[str, Any]] = Field(default_factory=list)
    rules: list[dict[str, Any]] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    tool_catalog: dict[str, list[str]] | None = None
    compiled_at: str | None = Field(default=None, max_length=40)
    compiler_version: str | None = Field(default=None, max_length=100)


class HarnessPromoteAliasRequest(StrictModel):
    """A guarded alias move: CAS on the caller's observed revision."""

    version_id: str = Field(min_length=1, max_length=300)
    expected_revision: int = Field(ge=0)
