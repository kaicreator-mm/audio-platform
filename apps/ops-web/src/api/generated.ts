// Generated from apps/ops-api/openapi.json. Do not edit by hand.

/* This is a structural type artifact; runtime requests live in client.ts. */
export type components = {
  schemas: {
    "Activity": { "actor_id"?: string | null; "details"?: { [key: string]: unknown; }; "id": string; "kind": string; "occurred_at": string; "operation_id"?: string | null; "song_id": string; };
    "AnalysisRequest": { "analyzer_kind"?: string; "input_version_id": string; "parameters"?: { [key: string]: unknown; }; "song_id": string; };
    "Asset": { "content_hash": string; "frame_count"?: number | null; "id": string; "kind": string; "media_type": string; "metadata"?: { [key: string]: unknown; }; "object_uri": string; "sample_rate_hz"?: number | null; "size_bytes": number; [key: string]: unknown; };
    "AssetAnalysis": { "asset_id": string; "items": Array<components["schemas"]["AssetAnalysisItem"]>; };
    "AssetAnalysisItem": { "cache_key": string; "id": string; "input_audio_hash": string; "model_checkpoint": string; "parameters"?: { [key: string]: unknown; }; "payload_hash": string; "payload_uri": string; "preprocessing_version": string; "producer": string; "result"?: unknown; "schema_version": string; "type": string; "version_id"?: string | null; [key: string]: unknown; };
    "AssetDiff": { "left_asset_id": string | null; "left_content_hash": string | null; "right_asset_id": string | null; "right_content_hash": string | null; "role": string; "same_content": boolean; "sample_rate_hz": components["schemas"]["SampleRates"]; "size_bytes_delta": number | null; };
    "AudioCapabilityList": { "items": Array<components["schemas"]["AudioCapabilityStatus"]>; };
    "AudioCapabilityStatus": { "availability": string; "capability_id": string; "category": string; "detail"?: string; "deterministic": boolean; "license": string; "provider": string; "provider_version"?: string | null; };
    "Benchmark": { "evidence_ref"?: string | null; "observed_at"?: string | null; "profile_id": string; "status": string; [key: string]: unknown; };
    "CanonicalizationRequest": { "input_version_id": string; "song_id": string; };
    "CleanupApproval-Input": { "approval_id": string; "approved_at": string; "approved_by": string; "audit_id"?: string | null; "candidate_set"?: Array<Array<string>>; "expires_at": string; "inventory_sha256": string; "schema": string; };
    "CleanupApproval-Output": { "approval_id": string; "approved_at": string; "approved_by": string; "audit_id"?: string | null; "candidate_set": Array<[string, string, string]>; "expires_at": string; "inventory_sha256": string; "schema": string; };
    "CleanupDeletion": { "bucket": string; "deleted_at": string; "key": string; "object_hash": string; "object_uri": string; "reason": string; };
    "CleanupResult": { "approval_id": string | null; "audit_ids": Array<string>; "candidate_count": number; "deleted_count": number; "deletions": Array<components["schemas"]["CleanupDeletion"]>; "dry_run": boolean; "inventory_sha256": string; };
    "DiagnosisClaim": { "asset_id": string | null; "frame_count": number | null; "metric": string; "sample_rate_hz": number | null; "status": string; };
    "DiagnosisRequest": { "policy_id": string; };
    "DiagnosisResult": { "claims": Array<components["schemas"]["DiagnosisClaim"]>; "evidence_refs": Array<string>; "limitations": Array<string>; "policy_id": string; "version_id": string; };
    "EvalCloseRequest": { "expected_state"?: string; };
    "EvalObjective": { "metric_id": string; "required_coverage": number; "required_raters": number; "run_id"?: string | null; "threshold"?: { [key: string]: unknown; }; };
    "EvalRun": { "candidate": string; "closed_at"?: string | null; "created_at": string; "created_by": string; "dataset_hash": string; "id": string; "objectives"?: Array<components["schemas"]["EvalObjective"]>; "passed"?: boolean | null; "result"?: { [key: string]: unknown; } | null; "spec_hash": string; "spec_id": string; "state": string; [key: string]: unknown; };
    "EvalRunCreate": { "candidate": string; "dataset_hash": string; "spec_hash": string; "spec_id": string; };
    "Evidence": { "candidate"?: string | null; "created_at"?: string | null; "dataset_hash"?: string | null; "evidence"?: { [key: string]: unknown; }; "passed"?: boolean | null; "result_hash"?: string | null; "run_id": string; "run_ref"?: string | null; "spec_hash"?: string | null; "spec_id"?: string | null; [key: string]: unknown; };
    "EvidenceExport": { "content_hash": string; "download_url": string; "expires_at": string | null; };
    "ExportReceipt": { "asset_id": string; "download_url": string; "expires_at": string | null; };
    "ExportRequest": { "asset_role"?: string; "disposition"?: string; };
    "FinalizeRequest": { "expected_state"?: string; };
    "GenerationRequest": { "evidence_key": string; "model_id": string; "parameters"?: { [key: string]: unknown; }; "provider_id": string; "song_id": string; "use_case": string; };
    "HarnessAliasAuditEntry": { "alias": "active" | "shadow" | "candidate"; "from_version_id": string | null; "package_id": string; "revision": number; "to_version_id": string; "updated_at": string; "updated_by": string; };
    "HarnessAliasEntry": { "alias": "active" | "shadow" | "candidate"; "package_id": string; "revision": number; "updated_at": string; "updated_by": string; "version_id": string; [key: string]: unknown; };
    "HarnessAliasResolution": { "alias": "active" | "shadow" | "candidate"; "execution_mode": string; "package_id": string; "revision": number; "risk_level": string; "status": string; "updated_at": string; "updated_by": string; "version_id": string; [key: string]: unknown; };
    "HarnessCompileReceipt": { "compiled_at": string; "compiler_version": string; "content_hash": string; "package_id": string; "primitives"?: Array<string>; "rules"?: Array<string>; "snapshot_id": string; "version_id": string; [key: string]: unknown; };
    "HarnessCompileRequest": { "compiled_at"?: string | null; "compiler_version"?: string | null; "primitives"?: Array<{ [key: string]: unknown; }>; "required_tools"?: Array<string>; "rules"?: Array<{ [key: string]: unknown; }>; "snapshot_id": string; "tool_catalog"?: { [key: string]: Array<string>; } | null; };
    "HarnessPackage": { "created_at": string; "depends_on"?: Array<string>; "description": string; "display_name": string; "package_id": string; "updated_at": string; [key: string]: unknown; };
    "HarnessPackageEntry": { "aliases"?: Array<components["schemas"]["HarnessAliasEntry"]>; "package": components["schemas"]["HarnessPackage"]; "versions"?: Array<components["schemas"]["HarnessVersion"]>; [key: string]: unknown; };
    "HarnessPin": { "alias": "active" | "shadow" | "candidate"; "alias_revision": number; "content_hash": string; "execution_mode": string; "package_id": string; "resolved_at": string; "risk_level": string; "snapshot_id": string; "version_id": string; };
    "HarnessPromoteAliasRequest": { "expected_revision": number; "version_id": string; };
    "HarnessSnapshot": { "compiled_at": string; "compiler_version": string; "content_hash": string; "package_id": string; "payload"?: { [key: string]: unknown; }; "snapshot_id": string; "version_id": string; [key: string]: unknown; };
    "HarnessSnapshotPin": { "compiled_at": string; "content_hash": string; "snapshot_id": string; [key: string]: unknown; };
    "HarnessSnapshotSummary": { "compiled_at": string; "compiler_version": string; "content_hash": string; "package_id": string; "snapshot_id": string; "version_id": string; [key: string]: unknown; };
    "HarnessVersion": { "created_at": string; "created_by": string; "execution_mode": string; "latest_snapshot"?: components["schemas"]["HarnessSnapshotPin"] | null; "package_id": string; "primitive_ids"?: Array<string>; "risk_level": string; "status": "draft" | "proposed" | "reviewed" | "validated" | "shadow" | "active" | "deprecated"; "updated_at"?: string | null; "version": string; "version_id": string; [key: string]: unknown; };
    "Health": { "dependencies"?: { [key: string]: string; }; "metrics"?: components["schemas"]["JobMetrics"] | null; "revision"?: components["schemas"]["Revision"] | null; "status": "ready" | "degraded"; };
    "HTTPValidationError": { "detail"?: Array<components["schemas"]["ValidationError"]>; };
    "ImportReceipt": { "asset": components["schemas"]["Asset"]; "version": components["schemas"]["Version"]; };
    "Job": { "attempt_count": number; "cancel_requested": boolean; "created_at": string; "error_code"?: string | null; "error_message"?: string | null; "finished_at"?: string | null; "heartbeat_at"?: string | null; "id": string; "kind": string; "max_attempts": number; "progress": number; "queue": string; "result"?: { [key: string]: unknown; } | null; "started_at"?: string | null; "state": "created" | "queued" | "running" | "succeeded" | "failed" | "cancelled"; "updated_at": string; [key: string]: unknown; };
    "JobMetrics": { "attempts_total"?: number; "cancelled"?: number; "created"?: number; "failed"?: number; "queued"?: number; "retries_inflight"?: number; "running"?: number; "stale_running"?: number; "succeeded"?: number; };
    "JobReceipt": { "correlation_id": string; "job_id": string; "state": string; };
    "Liveness": { "status": "ok"; };
    "Operation": { "created_at": string; "execution_record_id"?: string | null; "id": string; "input_version_ids_by_role"?: { [key: string]: string; }; "output_version_id": string; "parameters"?: { [key: string]: unknown; }; "type": string; [key: string]: unknown; };
    "Operator": { "created_at"?: string | null; "disabled": boolean; "display_name": string; "handle"?: string | null; "id": string; "revision"?: number; "role": string; "updated_at"?: string | null; [key: string]: unknown; };
    "OrphanApprovalRequest": { "inventory": components["schemas"]["OrphanInventory-Input"]; };
    "OrphanCleanupRequest": { "approval"?: components["schemas"]["CleanupApproval-Input"] | null; "dry_run"?: boolean; "inventory": components["schemas"]["OrphanInventory-Input"]; };
    "OrphanInventory-Input": { "audit_id"?: string | null; "candidates"?: Array<{ [key: string]: unknown; }>; "created_at": string; "grace_period_seconds": number; "inventory_sha256": string; "schema": string; };
    "OrphanInventory-Output": { "audit_id"?: string | null; "candidates": Array<components["schemas"]["OrphanObject"]>; "created_at": string; "grace_period_seconds": number; "inventory_sha256": string; "schema": string; };
    "OrphanObject": { "bucket": string; "content_hash": string; "created_at": string; "key": string; "object_uri": string; "size_bytes": number; };
    "Page_Activity_": { "items": Array<components["schemas"]["Activity"]>; "next_cursor": string | null; };
    "Page_Benchmark_": { "items": Array<components["schemas"]["Benchmark"]>; "next_cursor": string | null; };
    "Page_EvalRun_": { "items": Array<components["schemas"]["EvalRun"]>; "next_cursor": string | null; };
    "Page_Evidence_": { "items": Array<components["schemas"]["Evidence"]>; "next_cursor": string | null; };
    "Page_HarnessAliasAuditEntry_": { "items": Array<components["schemas"]["HarnessAliasAuditEntry"]>; "next_cursor": string | null; };
    "Page_HarnessAliasEntry_": { "items": Array<components["schemas"]["HarnessAliasEntry"]>; "next_cursor": string | null; };
    "Page_HarnessPackageEntry_": { "items": Array<components["schemas"]["HarnessPackageEntry"]>; "next_cursor": string | null; };
    "Page_HarnessSnapshotSummary_": { "items": Array<components["schemas"]["HarnessSnapshotSummary"]>; "next_cursor": string | null; };
    "Page_HarnessVersion_": { "items": Array<components["schemas"]["HarnessVersion"]>; "next_cursor": string | null; };
    "Page_Job_": { "items": Array<components["schemas"]["Job"]>; "next_cursor": string | null; };
    "Page_Operation_": { "items": Array<components["schemas"]["Operation"]>; "next_cursor": string | null; };
    "Page_Operator_": { "items": Array<components["schemas"]["Operator"]>; "next_cursor": string | null; };
    "Page_PerformanceOrder_": { "items": Array<components["schemas"]["PerformanceOrder"]>; "next_cursor": string | null; };
    "Page_PerformerTask_": { "items": Array<components["schemas"]["PerformerTask"]>; "next_cursor": string | null; };
    "Page_QcResult_": { "items": Array<components["schemas"]["QcResult"]>; "next_cursor": string | null; };
    "Page_Song_": { "items": Array<components["schemas"]["Song"]>; "next_cursor": string | null; };
    "PerformanceAssignment-Input": { "end_sample"?: number | null; "rationale"?: string | null; "role": string; "source": string; "start_sample"?: number | null; };
    "PerformanceAssignment-Output": { "end_sample"?: number | null; "rationale"?: string | null; "role": string; "source": string; "start_sample"?: number | null; };
    "PerformanceOrder": { "assignments": Array<components["schemas"]["PerformanceAssignment-Output"]>; "clone_licence_id"?: string | null; "created_at": string; "created_by": string; "id": string; "performer_task_id"?: string | null; "revision": number; "state": string; "updated_at": string; "version_id": string; [key: string]: unknown; };
    "PerformanceOrderCreate": { "assignments"?: Array<components["schemas"]["PerformanceAssignment-Input"]>; "clone_licence_id"?: string | null; "performer_task_id"?: string | null; "version_id": string; };
    "PerformanceOrderTransition": { "expected_revision": number; "next_state": string; };
    "PerformerTask": { "created_at": string; "due_at"?: string | null; "id": string; "performer_ref": string; "revision": number; "rights_evidence_ref": string; "song_id": string; "state": string; "updated_at": string; };
    "PerformerTaskCreate": { "due_at"?: string | null; "performer_ref": string; "rights_evidence_ref": string; "song_id": string; };
    "ProviderList": { "items": Array<components["schemas"]["ProviderStatus"]>; };
    "ProviderStatus": { "configured": boolean; "evidence_status": string; "model_bindings"?: Array<{ [key: string]: unknown; }>; "provider_id": string; };
    "QcResult": { "checks": { [key: string]: unknown; }; "created_at": string; "id": string; "submitted_by": string; "version_id": string; };
    "QcSubmitRequest": { "checks": { [key: string]: unknown; }; "version_id": string; };
    "Rating": { "created_at": string; "id": string; "item_id": string; "metric_id": string; "rater_id": string; "run_id": string; "value": unknown; };
    "ReasonRequest": { "reason": string; };
    "Revision": { "build"?: string | null; "schema_revision"?: string | null; "service": string; };
    "SampleRates": { "left": number | null; "right": number | null; };
    "SelectVersionRequest": { "expected_song_revision": number; };
    "Song": { "active_version_id": string | null; "created_at": string; "created_by": string; "id": string; "media_metadata"?: { [key: string]: unknown; }; "media_type"?: string | null; "relative_path"?: string | null; "revision": number; "size_bytes"?: number | null; "status": "draft" | "active" | "archived"; "title": string; "updated_at": string; [key: string]: unknown; };
    "SongCreate": { "title": string; };
    "StorageStatus": { "artifact_bucket"?: string | null; "asset_bucket"?: string | null; "backend"?: string | null; "capabilities"?: { [key: string]: string; } | null; "deletion_audit_count"?: number | null; "durable_reference_count"?: number | null; "endpoint_fingerprint"?: string | null; [key: string]: unknown; };
    "SweepResult": { "audit_ids": Array<string>; "deleted_count": number; "deletions": Array<components["schemas"]["CleanupDeletion"]>; };
    "SystemMetrics": { "jobs"?: components["schemas"]["JobMetrics"] | null; "revision": components["schemas"]["Revision"]; };
    "UploadImport": { "completed_parts"?: Array<{ [key: string]: unknown; }>; "upload_id": string; };
    "UploadPart": { "etag": string; "part_number": number; "size_bytes": number; };
    "UploadPartReceipt": { "etag": string; "part_number": number; "size_bytes": number; "state": string; "upload_id": string; };
    "UploadRequest": { "headers": { [key: string]: string; }; "method": "PUT"; "part_number": number | null; "url": string; };
    "UploadSession": { "completed_parts"?: Array<components["schemas"]["UploadPart"]>; "content_hash"?: string | null; "expires_at": string | null; "max_parts": number; "mode": "single" | "multipart"; "object_uri": string; "part_size": number | null; "requests": Array<components["schemas"]["UploadRequest"]>; "size_bytes"?: number | null; "upload_id": string; };
    "UploadSessionCreate": { "content_hash": string; "filename": string; "media_type": string; "multipart"?: boolean; "size_bytes": number; "song_id": string; };
    "UploadWriteReceipt": { "content_hash": string; "object_uri": string; "state": string; "upload_id": string; };
    "ValidationError": { "ctx"?: Record<string, never>; "input"?: unknown; "loc": Array<string | number>; "msg": string; "type": string; };
    "VerifyResult": { "asset_id": string; "audit_id": string | null; "content_hash": string; "size_bytes": number; "status": string; };
    "Version": { "asset_links": Array<components["schemas"]["VersionAssetLink"]>; "created_at": string; "id": string; "input_operation_id"?: string | null; "song_id"?: string | null; "state": "draft" | "final"; "work_id"?: string | null; [key: string]: unknown; };
    "VersionAssetLink": { "asset": components["schemas"]["Asset"]; "role": string; };
    "VersionComparison": { "asset_diffs": Array<components["schemas"]["AssetDiff"]>; "left_version_id": string; "limitations": Array<string>; "right_version_id": string; "same_version_content": boolean; };
    "VersionEdge": { "input_version_id": string; "operation_id": string; "output_version_id": string; "role": string; };
    "VersionGraph": { "active_version_id": string | null; "edges": Array<components["schemas"]["VersionEdge"]>; "nodes": Array<components["schemas"]["VersionNode"]>; };
    "VersionNode": { "input_operation_id": string | null; "version": components["schemas"]["Version"]; };
    "Waveform": { "asset_id": string; "frame_stride": number; "max": Array<number>; "min": Array<number>; "sample_rate_hz": number; };
  };
};

export type paths = {
  "/api/activities": {
    get: { responses: { content: components["schemas"]["Page_Activity_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/activities/{activity_id}": {
    get: { responses: { content: components["schemas"]["Activity"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/analysis": {
    post: { responses: { content: components["schemas"]["JobReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/{asset_id}": {
    get: { responses: { content: components["schemas"]["Asset"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/{asset_id}/analysis": {
    get: { responses: { content: components["schemas"]["AssetAnalysis"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/{asset_id}/download": {
    get: { responses: { content: unknown | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/{asset_id}/waveform": {
    get: { responses: { content: components["schemas"]["Waveform"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/imports": {
    post: { responses: { content: components["schemas"]["ImportReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/upload-sessions": {
    post: { responses: { content: components["schemas"]["UploadSession"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/uploads/{upload_id}": {
    put: { responses: { content: components["schemas"]["UploadWriteReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/assets/uploads/{upload_id}/parts/{part_number}": {
    put: { responses: { content: components["schemas"]["UploadPartReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/benchmarks": {
    get: { responses: { content: components["schemas"]["Page_Benchmark_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/benchmarks/{profile_id}": {
    get: { responses: { content: components["schemas"]["Benchmark"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/canonicalize": {
    post: { responses: { content: components["schemas"]["JobReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/eval/runs": {
    get: { responses: { content: components["schemas"]["Page_EvalRun_"] | components["schemas"]["HTTPValidationError"] } };
    post: { responses: { content: components["schemas"]["EvalRun"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/eval/runs/{run_id}": {
    get: { responses: { content: components["schemas"]["EvalRun"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/eval/runs/{run_id}/close": {
    post: { responses: { content: components["schemas"]["EvalRun"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/eval/runs/{run_id}/ratings": {
    post: { responses: { content: components["schemas"]["Rating"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/evidence": {
    get: { responses: { content: components["schemas"]["Page_Evidence_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/evidence/{run_id}": {
    get: { responses: { content: components["schemas"]["Evidence"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/evidence/{run_id}/exports": {
    post: { responses: { content: components["schemas"]["EvidenceExport"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/generation": {
    post: { responses: { content: components["schemas"]["JobReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages": {
    get: { responses: { content: components["schemas"]["Page_HarnessPackageEntry_"] } };
  };
  "/api/harness/packages/{package_id}": {
    get: { responses: { content: components["schemas"]["HarnessPackageEntry"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/aliases": {
    get: { responses: { content: components["schemas"]["Page_HarnessAliasEntry_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/aliases/{alias_kind}": {
    get: { responses: { content: components["schemas"]["HarnessAliasResolution"] | components["schemas"]["HTTPValidationError"] } };
    post: { responses: { content: components["schemas"]["HarnessAliasEntry"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/aliases/{alias_kind}/audit": {
    get: { responses: { content: components["schemas"]["Page_HarnessAliasAuditEntry_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/aliases/{alias_kind}/resolve": {
    get: { responses: { content: components["schemas"]["HarnessPin"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/snapshots": {
    get: { responses: { content: components["schemas"]["Page_HarnessSnapshotSummary_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/versions": {
    get: { responses: { content: components["schemas"]["Page_HarnessVersion_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/versions/{version}": {
    get: { responses: { content: components["schemas"]["HarnessVersion"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/packages/{package_id}/versions/{version}/compile": {
    post: { responses: { content: components["schemas"]["HarnessCompileReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/harness/snapshots/{snapshot_id}": {
    get: { responses: { content: components["schemas"]["HarnessSnapshot"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/jobs": {
    get: { responses: { content: components["schemas"]["Page_Job_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/jobs/{job_id}": {
    get: { responses: { content: components["schemas"]["Job"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/jobs/{job_id}/cancel": {
    post: { responses: { content: components["schemas"]["Job"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/jobs/{job_id}/retry": {
    post: { responses: { content: components["schemas"]["JobReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/operations": {
    get: { responses: { content: components["schemas"]["Page_Operation_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/operations/{operation_id}": {
    get: { responses: { content: components["schemas"]["Operation"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/operators": {
    get: { responses: { content: components["schemas"]["Page_Operator_"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/operators/{operator_id}": {
    get: { responses: { content: components["schemas"]["Operator"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/performance-orders": {
    get: { responses: { content: components["schemas"]["Page_PerformanceOrder_"] | components["schemas"]["HTTPValidationError"] } };
    post: { responses: { content: components["schemas"]["PerformanceOrder"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/performance-orders/{order_id}": {
    get: { responses: { content: components["schemas"]["PerformanceOrder"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/performance-orders/{order_id}/transition": {
    post: { responses: { content: components["schemas"]["PerformanceOrder"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/performers/tasks": {
    get: { responses: { content: components["schemas"]["Page_PerformerTask_"] | components["schemas"]["HTTPValidationError"] } };
    post: { responses: { content: components["schemas"]["PerformerTask"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/performers/tasks/{task_id}": {
    get: { responses: { content: components["schemas"]["PerformerTask"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/qc": {
    get: { responses: { content: components["schemas"]["Page_QcResult_"] | components["schemas"]["HTTPValidationError"] } };
    post: { responses: { content: components["schemas"]["QcResult"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/qc/{result_id}": {
    get: { responses: { content: components["schemas"]["QcResult"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/songs": {
    get: { responses: { content: components["schemas"]["Page_Song_"] | components["schemas"]["HTTPValidationError"] } };
    post: { responses: { content: components["schemas"]["Song"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/songs/{song_id}": {
    get: { responses: { content: components["schemas"]["Song"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/songs/{song_id}/versions": {
    get: { responses: { content: components["schemas"]["VersionGraph"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/songs/{song_id}/versions/{version_id}/select": {
    post: { responses: { content: components["schemas"]["Song"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/songs/scan": {
    post: { responses: { content: components["schemas"]["JobReceipt"] } };
  };
  "/api/status": {
    get: { responses: { content: { [key: string]: string; } } };
  };
  "/api/system/audio-capabilities": {
    get: { responses: { content: components["schemas"]["AudioCapabilityList"] } };
  };
  "/api/system/health": {
    get: { responses: { content: components["schemas"]["Health"] | components["schemas"]["Health"] } };
  };
  "/api/system/live": {
    get: { responses: { content: components["schemas"]["Liveness"] } };
  };
  "/api/system/metrics": {
    get: { responses: { content: components["schemas"]["SystemMetrics"] } };
  };
  "/api/system/providers": {
    get: { responses: { content: components["schemas"]["ProviderList"] } };
  };
  "/api/system/ready": {
    get: { responses: { content: components["schemas"]["Health"] | components["schemas"]["Health"] } };
  };
  "/api/system/storage": {
    get: { responses: { content: components["schemas"]["StorageStatus"] } };
  };
  "/api/system/storage/assets/{asset_id}/verify": {
    post: { responses: { content: components["schemas"]["VerifyResult"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/system/storage/ingestion/sweep": {
    post: { responses: { content: components["schemas"]["SweepResult"] } };
  };
  "/api/system/storage/orphans/approve": {
    post: { responses: { content: components["schemas"]["CleanupApproval-Output"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/system/storage/orphans/cleanup": {
    post: { responses: { content: components["schemas"]["CleanupResult"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/system/storage/orphans/scan": {
    post: { responses: { content: components["schemas"]["OrphanInventory-Output"] } };
  };
  "/api/versions/{version_id}": {
    get: { responses: { content: components["schemas"]["Version"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/versions/{version_id}/compare/{other_version_id}": {
    get: { responses: { content: components["schemas"]["VersionComparison"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/versions/{version_id}/diagnosis": {
    post: { responses: { content: components["schemas"]["DiagnosisResult"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/versions/{version_id}/exports": {
    post: { responses: { content: components["schemas"]["ExportReceipt"] | components["schemas"]["HTTPValidationError"] } };
  };
  "/api/versions/{version_id}/finalize": {
    post: { responses: { content: components["schemas"]["Version"] | components["schemas"]["HTTPValidationError"] } };
  };
};

// Named aliases over components["schemas"] — import these instead of handwritten DTOs.
export type Page<Item> = Omit<components["schemas"]["Page_Song_"], "items"> & { items: Item[] };
export type Activity = components["schemas"]["Activity"];
export type AnalysisRequest = components["schemas"]["AnalysisRequest"];
export type Asset = components["schemas"]["Asset"];
export type AssetAnalysis = components["schemas"]["AssetAnalysis"];
export type AssetAnalysisItem = components["schemas"]["AssetAnalysisItem"];
export type AssetDiff = components["schemas"]["AssetDiff"];
export type AudioCapabilityList = components["schemas"]["AudioCapabilityList"];
export type AudioCapabilityStatus = components["schemas"]["AudioCapabilityStatus"];
export type Benchmark = components["schemas"]["Benchmark"];
export type CanonicalizationRequest = components["schemas"]["CanonicalizationRequest"];
export type CleanupApproval = components["schemas"]["CleanupApproval-Output"];
export type CleanupDeletion = components["schemas"]["CleanupDeletion"];
export type CleanupResult = components["schemas"]["CleanupResult"];
export type DiagnosisClaim = components["schemas"]["DiagnosisClaim"];
export type DiagnosisRequest = components["schemas"]["DiagnosisRequest"];
export type DiagnosisResult = components["schemas"]["DiagnosisResult"];
export type EvalCloseRequest = components["schemas"]["EvalCloseRequest"];
export type EvalObjective = components["schemas"]["EvalObjective"];
export type EvalRun = components["schemas"]["EvalRun"];
export type EvalRunCreate = components["schemas"]["EvalRunCreate"];
export type Evidence = components["schemas"]["Evidence"];
export type EvidenceExport = components["schemas"]["EvidenceExport"];
export type ExportReceipt = components["schemas"]["ExportReceipt"];
export type ExportRequest = components["schemas"]["ExportRequest"];
export type FinalizeRequest = components["schemas"]["FinalizeRequest"];
export type GenerationRequest = components["schemas"]["GenerationRequest"];
export type HarnessAliasAuditEntry = components["schemas"]["HarnessAliasAuditEntry"];
export type HarnessAliasEntry = components["schemas"]["HarnessAliasEntry"];
export type HarnessAliasResolution = components["schemas"]["HarnessAliasResolution"];
export type HarnessCompileReceipt = components["schemas"]["HarnessCompileReceipt"];
export type HarnessCompileRequest = components["schemas"]["HarnessCompileRequest"];
export type HarnessPackage = components["schemas"]["HarnessPackage"];
export type HarnessPackageEntry = components["schemas"]["HarnessPackageEntry"];
export type HarnessPin = components["schemas"]["HarnessPin"];
export type HarnessPromoteAliasRequest = components["schemas"]["HarnessPromoteAliasRequest"];
export type HarnessSnapshot = components["schemas"]["HarnessSnapshot"];
export type HarnessSnapshotPin = components["schemas"]["HarnessSnapshotPin"];
export type HarnessSnapshotSummary = components["schemas"]["HarnessSnapshotSummary"];
export type HarnessVersion = components["schemas"]["HarnessVersion"];
export type Health = components["schemas"]["Health"];
export type ImportReceipt = components["schemas"]["ImportReceipt"];
export type Job = components["schemas"]["Job"];
export type JobMetrics = components["schemas"]["JobMetrics"];
export type JobReceipt = components["schemas"]["JobReceipt"];
export type Liveness = components["schemas"]["Liveness"];
export type Operation = components["schemas"]["Operation"];
export type Operator = components["schemas"]["Operator"];
export type OrphanApprovalRequest = components["schemas"]["OrphanApprovalRequest"];
export type OrphanCleanupRequest = components["schemas"]["OrphanCleanupRequest"];
export type OrphanInventory = components["schemas"]["OrphanInventory-Output"];
export type OrphanObject = components["schemas"]["OrphanObject"];
export type Page_Activity_ = components["schemas"]["Page_Activity_"];
export type Page_Benchmark_ = components["schemas"]["Page_Benchmark_"];
export type Page_EvalRun_ = components["schemas"]["Page_EvalRun_"];
export type Page_Evidence_ = components["schemas"]["Page_Evidence_"];
export type Page_HarnessAliasAuditEntry_ = components["schemas"]["Page_HarnessAliasAuditEntry_"];
export type Page_HarnessAliasEntry_ = components["schemas"]["Page_HarnessAliasEntry_"];
export type Page_HarnessPackageEntry_ = components["schemas"]["Page_HarnessPackageEntry_"];
export type Page_HarnessSnapshotSummary_ = components["schemas"]["Page_HarnessSnapshotSummary_"];
export type Page_HarnessVersion_ = components["schemas"]["Page_HarnessVersion_"];
export type Page_Job_ = components["schemas"]["Page_Job_"];
export type Page_Operation_ = components["schemas"]["Page_Operation_"];
export type Page_Operator_ = components["schemas"]["Page_Operator_"];
export type Page_PerformanceOrder_ = components["schemas"]["Page_PerformanceOrder_"];
export type Page_PerformerTask_ = components["schemas"]["Page_PerformerTask_"];
export type Page_QcResult_ = components["schemas"]["Page_QcResult_"];
export type PerformanceAssignment = components["schemas"]["PerformanceAssignment-Output"];
export type PerformanceOrder = components["schemas"]["PerformanceOrder"];
export type PerformanceOrderCreate = components["schemas"]["PerformanceOrderCreate"];
export type PerformanceOrderTransition = components["schemas"]["PerformanceOrderTransition"];
export type PerformerTask = components["schemas"]["PerformerTask"];
export type PerformerTaskCreate = components["schemas"]["PerformerTaskCreate"];
export type ProviderList = components["schemas"]["ProviderList"];
export type ProviderStatus = components["schemas"]["ProviderStatus"];
export type QcResult = components["schemas"]["QcResult"];
export type QcSubmitRequest = components["schemas"]["QcSubmitRequest"];
export type Rating = components["schemas"]["Rating"];
export type ReasonRequest = components["schemas"]["ReasonRequest"];
export type Revision = components["schemas"]["Revision"];
export type SampleRates = components["schemas"]["SampleRates"];
export type SelectVersionRequest = components["schemas"]["SelectVersionRequest"];
export type Song = components["schemas"]["Song"];
export type SongCreate = components["schemas"]["SongCreate"];
export type StorageStatus = components["schemas"]["StorageStatus"];
export type SweepResult = components["schemas"]["SweepResult"];
export type SystemMetrics = components["schemas"]["SystemMetrics"];
export type UploadImport = components["schemas"]["UploadImport"];
export type UploadPart = components["schemas"]["UploadPart"];
export type UploadPartReceipt = components["schemas"]["UploadPartReceipt"];
export type UploadRequest = components["schemas"]["UploadRequest"];
export type UploadSession = components["schemas"]["UploadSession"];
export type UploadSessionCreate = components["schemas"]["UploadSessionCreate"];
export type UploadWriteReceipt = components["schemas"]["UploadWriteReceipt"];
export type VerifyResult = components["schemas"]["VerifyResult"];
export type Version = components["schemas"]["Version"];
export type VersionAssetLink = components["schemas"]["VersionAssetLink"];
export type VersionComparison = components["schemas"]["VersionComparison"];
export type VersionEdge = components["schemas"]["VersionEdge"];
export type VersionGraph = components["schemas"]["VersionGraph"];
export type VersionNode = components["schemas"]["VersionNode"];
export type Waveform = components["schemas"]["Waveform"];
