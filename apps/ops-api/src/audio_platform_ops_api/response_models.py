"""Documentation-only response DTOs for the ops API (P3-01).

These models declare the JSON shapes clients may rely on for each route's
success response.  They are attached per-route through FastAPI's
``responses={code: {"model": ...}}`` argument, which feeds the OpenAPI
contract but does not validate or filter runtime responses: the routes keep
returning exactly what the application service produced.  Adding or editing a
model here must never change transport behavior.

``extra="allow"`` is used on row-shaped DTOs because the service returns the
full repository row plus decoded JSON payloads; the named fields document the
surface the operator console relies on while the wire may carry more.
"""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None


class Song(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    title: str
    status: Literal["draft", "active", "archived"]
    revision: int
    active_version_id: str | None
    created_by: str
    created_at: str
    updated_at: str
    relative_path: str | None = None
    size_bytes: int | None = None
    media_type: str | None = None
    media_metadata: dict[str, Any] = Field(default_factory=dict)


class Operator(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    handle: str | None = None
    display_name: str
    role: str
    disabled: bool
    revision: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class Asset(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    kind: str
    object_uri: str
    content_hash: str
    size_bytes: int
    media_type: str
    sample_rate_hz: int | None = None
    frame_count: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class VersionAssetLink(BaseModel):
    role: str
    asset: Asset


class Version(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    song_id: str | None = None
    work_id: str | None = None
    state: Literal["draft", "final"]
    asset_links: list[VersionAssetLink]
    input_operation_id: str | None = None
    created_at: str


class VersionEdge(BaseModel):
    operation_id: str
    role: str
    input_version_id: str
    output_version_id: str


class VersionNode(BaseModel):
    version: Version
    input_operation_id: str | None


class VersionGraph(BaseModel):
    nodes: list[VersionNode]
    edges: list[VersionEdge]
    active_version_id: str | None


class Job(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    kind: str
    queue: str
    state: Literal["created", "queued", "running", "succeeded", "failed", "cancelled"]
    attempt_count: int
    max_attempts: int
    cancel_requested: bool
    progress: int
    started_at: str | None = None
    finished_at: str | None = None
    heartbeat_at: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    result: dict[str, Any] | None = None
    created_at: str
    updated_at: str


class JobReceipt(BaseModel):
    job_id: str
    state: str
    correlation_id: str


class QcResult(BaseModel):
    id: str
    version_id: str
    checks: dict[str, Any]
    submitted_by: str
    created_at: str


class PerformerTask(BaseModel):
    id: str
    song_id: str
    performer_ref: str
    rights_evidence_ref: str
    state: str
    due_at: str | None = None
    revision: int
    created_at: str
    updated_at: str


class PerformanceAssignment(BaseModel):
    source: str
    role: str
    start_sample: int | None = None
    end_sample: int | None = None
    rationale: str | None = None


class PerformanceOrder(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    version_id: str
    performer_task_id: str | None = None
    state: str
    assignments: list[PerformanceAssignment]
    clone_licence_id: str | None = None
    revision: int
    created_by: str
    created_at: str
    updated_at: str


class UploadRequest(BaseModel):
    part_number: int | None
    method: Literal["PUT"]
    url: str
    headers: dict[str, str]


class UploadPart(BaseModel):
    part_number: int
    etag: str
    size_bytes: int


class UploadSession(BaseModel):
    upload_id: str
    mode: Literal["single", "multipart"]
    object_uri: str
    requests: list[UploadRequest]
    expires_at: str | None
    part_size: int | None
    max_parts: int
    content_hash: str | None = None
    size_bytes: int | None = None
    completed_parts: list[UploadPart] = Field(default_factory=list)


class UploadWriteReceipt(BaseModel):
    upload_id: str
    state: str
    content_hash: str
    object_uri: str


class UploadPartReceipt(BaseModel):
    upload_id: str
    state: str
    part_number: int
    etag: str
    size_bytes: int


class ImportReceipt(BaseModel):
    asset: Asset
    version: Version


class Operation(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    type: str
    output_version_id: str
    execution_record_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    input_version_ids_by_role: dict[str, str] = Field(default_factory=dict)
    created_at: str


class Activity(BaseModel):
    id: str
    song_id: str
    operation_id: str | None = None
    kind: str
    actor_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    occurred_at: str


class EvalObjective(BaseModel):
    run_id: str | None = None
    metric_id: str
    required_coverage: int
    required_raters: int
    threshold: dict[str, Any] = Field(default_factory=dict)


class EvalRun(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    spec_id: str
    spec_hash: str
    candidate: str
    dataset_hash: str
    state: str
    objectives: list[EvalObjective] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    passed: bool | None = None
    created_by: str
    created_at: str
    closed_at: str | None = None


class Rating(BaseModel):
    id: str
    run_id: str
    item_id: str
    metric_id: str
    rater_id: str
    value: Any
    created_at: str


class ProviderStatus(BaseModel):
    provider_id: str
    configured: bool
    evidence_status: str
    model_bindings: list[dict[str, Any]] = Field(default_factory=list)


class ProviderList(BaseModel):
    items: list[ProviderStatus]


class StorageStatus(BaseModel):
    model_config = ConfigDict(extra="allow")

    backend: str | None = None
    endpoint_fingerprint: str | None = None
    asset_bucket: str | None = None
    artifact_bucket: str | None = None
    capabilities: dict[str, str] | None = None
    durable_reference_count: int | None = None
    deletion_audit_count: int | None = None


class OrphanObject(BaseModel):
    bucket: str
    key: str
    object_uri: str
    content_hash: str
    size_bytes: int
    created_at: str


class OrphanInventory(BaseModel):
    schema_: str = Field(alias="schema")
    created_at: str
    grace_period_seconds: int
    candidates: list[OrphanObject]
    inventory_sha256: str
    audit_id: str | None = None


class CleanupApproval(BaseModel):
    schema_: str = Field(alias="schema")
    approval_id: str
    inventory_sha256: str
    approved_at: str
    expires_at: str
    approved_by: str
    candidate_set: list[tuple[str, str, str]]
    audit_id: str | None = None


class CleanupDeletion(BaseModel):
    bucket: str
    key: str
    object_uri: str
    object_hash: str
    deleted_at: str
    reason: str


class CleanupResult(BaseModel):
    inventory_sha256: str
    approval_id: str | None
    dry_run: bool
    candidate_count: int
    deleted_count: int
    deletions: list[CleanupDeletion]
    audit_ids: list[str]


class SweepResult(BaseModel):
    deleted_count: int
    audit_ids: list[str]
    deletions: list[CleanupDeletion]


class VerifyResult(BaseModel):
    asset_id: str
    status: str
    content_hash: str
    size_bytes: int
    audit_id: str | None


class Waveform(BaseModel):
    asset_id: str
    sample_rate_hz: int
    frame_stride: int
    min: list[float]
    max: list[float]


class AssetAnalysisItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    cache_key: str
    type: str
    producer: str
    model_checkpoint: str
    preprocessing_version: str
    input_audio_hash: str
    schema_version: str
    payload_uri: str
    payload_hash: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    version_id: str | None = None
    result: Any = None


class AssetAnalysis(BaseModel):
    asset_id: str
    items: list[AssetAnalysisItem]


class SampleRates(BaseModel):
    left: int | None
    right: int | None


class AssetDiff(BaseModel):
    role: str
    left_asset_id: str | None
    right_asset_id: str | None
    left_content_hash: str | None
    right_content_hash: str | None
    same_content: bool
    size_bytes_delta: int | None
    sample_rate_hz: SampleRates


class VersionComparison(BaseModel):
    left_version_id: str
    right_version_id: str
    same_version_content: bool
    asset_diffs: list[AssetDiff]
    limitations: list[str]


class DiagnosisClaim(BaseModel):
    metric: str
    status: str
    asset_id: str | None
    sample_rate_hz: int | None
    frame_count: int | None


class DiagnosisResult(BaseModel):
    version_id: str
    policy_id: str
    claims: list[DiagnosisClaim]
    evidence_refs: list[str]
    limitations: list[str]


class ExportReceipt(BaseModel):
    asset_id: str
    download_url: str
    expires_at: str | None


class Evidence(BaseModel):
    model_config = ConfigDict(extra="allow")

    run_id: str
    spec_id: str | None = None
    spec_hash: str | None = None
    candidate: str | None = None
    dataset_hash: str | None = None
    result_hash: str | None = None
    run_ref: str | None = None
    passed: bool | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None


class EvidenceExport(BaseModel):
    content_hash: str
    download_url: str
    expires_at: str | None


class Benchmark(BaseModel):
    model_config = ConfigDict(extra="allow")

    profile_id: str
    status: str
    evidence_ref: str | None = None
    observed_at: str | None = None


class Revision(BaseModel):
    service: str
    schema_revision: str | None = None
    build: str | None = None


class JobMetrics(BaseModel):
    created: int = 0
    queued: int = 0
    running: int = 0
    succeeded: int = 0
    failed: int = 0
    cancelled: int = 0
    attempts_total: int = 0
    retries_inflight: int = 0
    stale_running: int = 0


class SystemMetrics(BaseModel):
    revision: Revision
    jobs: JobMetrics | None = None


class Liveness(BaseModel):
    status: Literal["ok"]


class Health(BaseModel):
    status: Literal["ready", "degraded"]
    dependencies: dict[str, str] = Field(default_factory=dict)
    revision: Revision | None = None
    metrics: JobMetrics | None = None


# ------------------------------------------------------- Harness registry
# (P0-09). Row-shaped DTOs document the registry read models and use-case
# results; ``extra="allow"`` mirrors the other row DTOs (the wire may carry
# more columns than the documented surface).


class HarnessAliasEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    package_id: str
    alias: Literal["active", "shadow", "candidate"]
    version_id: str
    revision: int
    updated_at: str
    updated_by: str


class HarnessAliasResolution(BaseModel):
    model_config = ConfigDict(extra="allow")

    package_id: str
    alias: Literal["active", "shadow", "candidate"]
    version_id: str
    revision: int
    updated_at: str
    updated_by: str
    status: str
    execution_mode: str
    risk_level: str


class HarnessVersion(BaseModel):
    model_config = ConfigDict(extra="allow")

    version_id: str
    package_id: str
    version: str
    status: Literal["draft", "proposed", "reviewed", "validated", "shadow", "active", "deprecated"]
    execution_mode: str
    risk_level: str
    primitive_ids: list[str] = Field(default_factory=list)
    created_at: str
    created_by: str
    updated_at: str | None = None
    latest_snapshot: HarnessSnapshotPin | None = None


class HarnessSnapshotPin(BaseModel):
    model_config = ConfigDict(extra="allow")

    snapshot_id: str
    content_hash: str
    compiled_at: str


class HarnessPackage(BaseModel):
    """The package ROW (the ``package`` object of the registry read model)."""

    model_config = ConfigDict(extra="allow")

    package_id: str
    display_name: str
    description: str
    depends_on: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class HarnessPackageEntry(BaseModel):
    """One package list/detail row: the package plus its versions and alias
    pointers nested under their own keys (the ``package_registry_view`` wire
    shape; P0-15 fixed the earlier flat declaration)."""

    model_config = ConfigDict(extra="allow")

    package: HarnessPackage
    versions: list[HarnessVersion] = Field(default_factory=list)
    aliases: list[HarnessAliasEntry] = Field(default_factory=list)


class HarnessSnapshotSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    snapshot_id: str
    package_id: str
    version_id: str
    compiler_version: str
    compiled_at: str
    content_hash: str


class HarnessSnapshot(HarnessSnapshotSummary):
    payload: dict[str, Any] = Field(default_factory=dict)


class HarnessCompileReceipt(HarnessSnapshotSummary):
    primitives: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)


class HarnessPin(BaseModel):
    package_id: str
    alias: Literal["active", "shadow", "candidate"]
    alias_revision: int
    version_id: str
    snapshot_id: str
    content_hash: str
    execution_mode: str
    risk_level: str
    resolved_at: str


class HarnessAliasAuditEntry(BaseModel):
    package_id: str
    alias: Literal["active", "shadow", "candidate"]
    from_version_id: str | None
    to_version_id: str
    revision: int
    updated_at: str
    updated_by: str


HarnessVersion.model_rebuild()


__all__ = [
    "AudioCapabilityList",
    "AudioCapabilityStatus",
    "Activity",
    "Asset",
    "AssetAnalysis",
    "AssetAnalysisItem",
    "AssetDiff",
    "Benchmark",
    "CleanupApproval",
    "CleanupDeletion",
    "CleanupResult",
    "DiagnosisClaim",
    "DiagnosisResult",
    "EvalObjective",
    "EvalRun",
    "Evidence",
    "EvidenceExport",
    "ExportReceipt",
    "Health",
    "HarnessAliasAuditEntry",
    "HarnessAliasEntry",
    "HarnessAliasResolution",
    "HarnessCompileReceipt",
    "HarnessPackage",
    "HarnessPackageEntry",
    "HarnessPin",
    "HarnessSnapshot",
    "HarnessSnapshotPin",
    "HarnessSnapshotSummary",
    "HarnessVersion",
    "ImportReceipt",
    "Job",
    "JobMetrics",
    "JobReceipt",
    "Liveness",
    "Operation",
    "Operator",
    "OrphanInventory",
    "OrphanObject",
    "Page",
    "PerformanceAssignment",
    "PerformanceOrder",
    "PerformerTask",
    "ProviderList",
    "ProviderStatus",
    "QcResult",
    "Rating",
    "Revision",
    "SampleRates",
    "Song",
    "StorageStatus",
    "SweepResult",
    "SystemMetrics",
    "UploadPart",
    "UploadPartReceipt",
    "UploadRequest",
    "UploadSession",
    "UploadWriteReceipt",
    "VerifyResult",
    "Version",
    "VersionAssetLink",
    "VersionComparison",
    "VersionEdge",
    "VersionGraph",
    "VersionNode",
    "Waveform",
]


class AudioCapabilityStatus(BaseModel):
    capability_id: str
    category: str
    provider: str
    provider_version: str | None = None
    license: str
    availability: str
    deterministic: bool
    detail: str = ""


class AudioCapabilityList(BaseModel):
    items: list[AudioCapabilityStatus]
