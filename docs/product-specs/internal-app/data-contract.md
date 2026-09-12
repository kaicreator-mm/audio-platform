Schema: audio-platform.internal-app-decision/v1
Gate: HCD-03
Status: accepted
Accepted by: Sol (technical owner)
Accepted at: 2026-08-27T19:10:46+06:30
Decision reference: adr/0027-internal-app-data.md

# Internal application data contract

## Exact values

PostgreSQL is durable truth. Identifiers are non-empty `TEXT`; timestamps are
UTC `TIMESTAMPTZ`; hashes are lowercase `CHAR(64)` with a hexadecimal check;
structured payloads are `JSONB` produced by the repository's canonical encoder.
Foreign-key delete behavior is `RESTRICT` unless this contract says `CASCADE`.
All list indexes end with the primary identifier to make ordering deterministic.
Every column is `NOT NULL` unless its declaration below says `NULL`; `created_at`
and `updated_at` default to `now()`. Non-unique index names are
`ix_{table}_{ordered_columns}` and unique-constraint names are
`uq_{table}_{ordered_columns}`. Each filterable list repository creates the
matching filter columns followed by `(created_at,id)`; no unordered list query
is accepted.

The linear Alembic chain is:

| Revision | Physical result |
| --- | --- |
| `0001_phase2_foundation_baseline` | Execute or verify the unchanged `infra/postgres/001_phase2_foundation.sql` objects |
| `0002_operators` | `operators` |
| `0003_songs` | `songs` |
| `0004_asset_version_graph` | `assets`, existing `track_versions`, `version_assets` |
| `0005_transform_operations` | Existing `transform_operations`, existing `operation_inputs`, new `activities` |
| `0006_artifact_links` | Existing `artifact_blobs` mapped as analysis artifacts; existing `version_artifacts` retained |
| `0007_jobs_audit` | `jobs`, `audit_events` |
| `0008_eval_runs_evidence` | `eval_runs`, `eval_objectives`, `eval_evidence_bindings`; existing `eval_evidence` retained |
| `0009_eval_ratings` | `eval_ratings` |
| `0010_upload_sessions` | `upload_sessions` and its repository |
| `0011_qc_results` | Human-gated `qc_results` |
| `0012_performer_tasks` | Human-gated `performer_tasks` |
| `0013_job_runtime_fields` | Additive worker progress, lease and RQ identity fields on `jobs` |
| `0014_upload_storage_fields` | Additive object-store and multipart fields on `upload_sessions` |

New table contracts are:

- `operators(id PK, handle TEXT UNIQUE, display_name TEXT, role TEXT,
  disabled BOOLEAN DEFAULT false, revision BIGINT DEFAULT 0, created_at,
  updated_at)`, where role is one of `viewer`, `operator`, `reviewer`, `admin`
  and revision is non-negative.
- `songs(id PK, title TEXT, status TEXT DEFAULT 'draft', active_version_id TEXT
  NULL FK track_versions.id, created_by FK operators.id, revision BIGINT DEFAULT
  0, created_at, updated_at)`, where status is `draft`, `active`, or `archived`
  and revision is non-negative.
- `assets(id PK, kind TEXT, object_uri TEXT UNIQUE, content_hash CHAR(64),
  size_bytes BIGINT, media_type TEXT, sample_rate_hz INTEGER NULL,
  frame_count BIGINT NULL, created_by FK operators.id, created_at)`. Size and
  optional timeline values are non-negative. Rows are append-only.
- Existing `track_versions(id PK, work_id, assets_json, created_at)` is retained;
  `work_id` is the logical `songs.id`. Upgrade does not add an unsafe FK over
  unknown legacy rows. `version_assets(version_id FK track_versions.id,
  role TEXT, asset_id FK assets.id, created_at, PK(version_id, role),
  UNIQUE(version_id, asset_id))` is append-only.
- Existing `version_lifecycle(version_id PK FK track_versions.id, state,
  updated_at)` remains the sole mutable version-state table; state is `draft` or
  `final`. Transport `Version.state` is read from this row. New versions insert
  lifecycle `draft` in the same transaction; finalize performs the only allowed
  `draft` to `final` transition.
- For new versions, `version_assets` is canonical relational link truth and
  `track_versions.assets_json` is an immutable compatibility snapshot of the
  same sorted `role -> asset_id` mapping. Every write produces both in one
  transaction and every read verifies equality. Revision 0004 backfills links
  only for legacy snapshots that are exactly a string-to-string mapping; any
  other legacy shape remains compatibility-only and cannot be selected or
  finalized until an explicit import migration converts it.
- Existing `transform_operations` and `operation_inputs` stay canonical.
  `activities(id PK, song_id FK songs.id, operation_id FK
  transform_operations.id NULL, kind TEXT, actor_id FK operators.id NULL,
  details_json JSONB, occurred_at)` is append-only and indexed by
  `(song_id, occurred_at, id)`.
- Existing `artifact_blobs` is the physical analysis-artifact table and maps
  to ORM `AnalysisArtifact`; no duplicate `analysis_artifacts` table is
  created. Existing `version_artifacts` stays physical and canonical.
- `jobs(id PK, kind TEXT, queue TEXT, state TEXT, idempotency_key TEXT UNIQUE,
  operation_id TEXT NULL, payload_hash CHAR(64), payload_json JSONB,
  result_json JSONB NULL, error_code TEXT NULL, error_message TEXT NULL,
  attempt_count INTEGER DEFAULT 0, max_attempts INTEGER, correlation_id TEXT,
  requested_by FK operators.id, cancel_requested BOOLEAN DEFAULT false,
  queued_at NULL, started_at NULL, heartbeat_at NULL, finished_at NULL,
  created_at, updated_at)`.
  State/queue/kind values come from HCD-04; counts are non-negative.
- `audit_events(id TEXT PK, operator_id FK operators.id NULL, action TEXT,
  resource_type TEXT, resource_id TEXT, correlation_id TEXT, details_json
  JSONB, occurred_at)` is append-only and indexed by
  `(resource_type, resource_id, occurred_at, id)` and
  `(operator_id, occurred_at, id)`.
- `eval_runs(id PK, spec_id TEXT, spec_hash CHAR(64), candidate TEXT,
  dataset_hash CHAR(64), state TEXT, result_json JSONB NULL, passed BOOLEAN
  NULL, created_by FK operators.id, created_at, closed_at NULL)`, where state is
  `open` or `closed`; result/passed are null only while open.
- `eval_objectives(run_id FK eval_runs.id ON DELETE CASCADE, metric_id TEXT,
  required_coverage INTEGER, required_raters INTEGER, threshold_json JSONB,
  PK(run_id, metric_id))`. Values come only from a loaded, hashed eval spec.
- `eval_evidence_bindings(run_id FK eval_runs.id, spec_id, spec_hash,
  candidate, evidence_run_id, PK(run_id, spec_id, candidate,
  evidence_run_id))` references the full existing `eval_evidence` composite
  key and is append-only.
- `eval_ratings(id PK, run_id FK eval_runs.id, item_id TEXT, metric_id TEXT,
  rater_id FK operators.id, value_json JSONB, created_at,
  UNIQUE(run_id, item_id, metric_id, rater_id))` is append-only.
- Human-gated `qc_results(id PK, version_id FK track_versions.id, checks_json
  JSONB, submitted_by FK operators.id, created_at)` is append-only. Software
  validates structure only; the check values are real operator observations.
- Human-gated `performer_tasks(id PK, song_id FK songs.id, performer_ref TEXT,
  rights_evidence_ref TEXT, state TEXT, due_at TIMESTAMPTZ NULL, revision BIGINT
  DEFAULT 0, created_at, updated_at)` uses state `authorized`, `in_progress`,
  `completed`, or `cancelled`. Creation requires the exact accepted rights
  evidence; the schema does not infer performer consent.
- `performance_orders(id PK, version_id FK track_versions.id,
  performer_task_id TEXT NULL, state TEXT, assignments_json JSONB,
  clone_licence_id TEXT NULL, revision BIGINT DEFAULT 0,
  created_by FK operators.id, created_at, updated_at)` stores explicit
  recording assignments and optimistic state transitions. The initial intranet
  slice accepts human assignments only; synthetic sources remain fail-closed
  until their independent evidence-bound capability is enabled.
- `upload_sessions(id PK, operator_id FK operators.id, song_id FK songs.id,
  bucket TEXT, object_key TEXT, content_hash CHAR(64), size_bytes BIGINT,
  media_type TEXT, mode TEXT, state TEXT, multipart_upload_id TEXT NULL,
  completed_parts_json JSONB, object_uri TEXT NULL, expires_at, revision BIGINT DEFAULT 0, created_at,
  updated_at)`. Mode is `single` or `multipart`; state is `created`,
  `uploading`, `completed`, `imported`, `expired`, or `aborted`; size/revision
  are non-negative. `(bucket, object_key)` is unique and session rows are
  mutable only through optimistic state transitions.

## Interfaces and states

Ports use immutable domain records, never ORM types. All repositories expose
`get(id: str) -> T | None`; list methods expose
`list_page(*, after: str | None, limit: int) -> Page[T]`, with `limit` from 1
through 100, ascending `(created_at, id)` ordering unless a table-specific index above
is named. Cursors are opaque base64url encodings of the complete sort tuple.
`Page[T]` is the immutable pair `items: tuple[T, ...]` and
`next_cursor: str | None`; an empty page has an empty tuple and null cursor.

Write signatures are fixed as follows:

```text
OperatorRepository.add(operator) -> Operator
OperatorRepository.save(operator, expected_revision) -> Operator
SongRepository.add(song) -> Song
SongRepository.save(song, expected_revision) -> Song
AssetRepository.add(asset) -> Asset
VersionRepository.add(version, asset_links) -> TrackVersion
VersionRepository.select_active(song_id, version_id, expected_song_revision) -> Song
VersionRepository.finalize(version_id, expected_state='draft') -> TrackVersion
OperationRepository.add(operation, inputs, activity) -> TransformOperation
ArtifactRepository.add(artifact, version_links) -> AnalysisArtifact
JobRepository.add(job) -> Job
JobRepository.transition(job_id, expected_state, next_state, patch) -> Job
AuditRepository.append(event) -> AuditEvent
EvalRepository.create_run(run, objectives) -> EvalRun
EvalRepository.add_rating(rating) -> EvalRating
EvalRepository.close_run(run_id, expected_state='open') -> EvalRun
UploadSessionRepository.add(session) -> UploadSession
UploadSessionRepository.transition(upload_id, expected_state, next_state, expected_revision, patch) -> UploadSession
```

Duplicate calls with the same identifier and canonical content return the
existing value. Reuse with different content raises `ContentConflict`.
Optimistic updates require the current revision/state and raise
`RevisionConflict` or `StateConflict` on mismatch.

`UnitOfWork` exposes repository properties plus `commit()` and `rollback()` and
is a context manager. Exiting without commit rolls back. Starting a nested unit
of work raises `NestedUnitOfWorkError`.

Application command/query signatures for `LUN-APP-02` through `LUN-APP-18` are:

| Operation | Required input | Result | Additional stable errors |
| --- | --- | --- | --- |
| `CreateSong` | `operator_id, title, idempotency_key` | new `Song` in `draft` | `invalid_title` |
| `ImportCompletedAsset` | `operator_id, upload_id, completed_parts, idempotency_key` | imported `UploadSession`, immutable `Asset`, and one root `TrackVersion` | `upload_not_completed`, `object_integrity_error` |
| `RequestAnalysis` | `operator_id, song_id, input_version_id, analyzer_kind, parameters, idempotency_key` | durable `Job` | `analyzer_unavailable` |
| `CompleteAnalysis` | `job_id, expected_state, operation_id, input_roles, output_assets, artifacts` | one `TransformOperation`, exactly one output `TrackVersion`, links, activity, and succeeded `Job` | `result_integrity_error` |
| `SelectActiveVersion` | `operator_id, song_id, version_id, expected_song_revision` | revised `Song` | `version_song_mismatch` |
| `FinalizeVersion` | `operator_id, version_id, expected_state` | `TrackVersion` lifecycle `final` | `required_artifact_missing`, `eval_requirement_unsatisfied` |
| `ExportAsset` | `operator_id, version_id, asset_role, disposition` | `AuthorizedExportIntent(asset_id, operator_id, disposition)` | `asset_role_missing`, `export_not_authorized` |
| `CreateEvalRun` | `operator_id, spec_id, spec_hash, candidate, dataset_hash, idempotency_key` | open `EvalRun` with objectives loaded from the exact spec | `spec_binding_mismatch` |
| `SubmitEvalRating` | `rater_id, run_id, item_id, metric_id, value` | immutable `EvalRating` | `run_closed`, `metric_not_declared`, `duplicate_rating` |
| `CloseEvalRun` | `operator_id, run_id, expected_state` | closed `EvalRun` plus computed metric results | `coverage_incomplete`, `raters_incomplete`, `invalid_rating_domain` |
| `DiagnoseVersion` | `operator_id, version_id, policy_id` | claims, evidence references, and limitations from `DiagnosticPolicy` | `diagnostic_policy_missing` |
| `QueryEvidence` | exact evidence key or page filters | immutable evidence records | `evidence_binding_mismatch` |
| `QueryBenchmarks` | profile ID or page query | status records; missing evidence is `unknown` | none beyond common query errors |
| `RequestGeneration` | `operator_id, song_id, use_case, provider_id, model_id, evidence_key, parameters, idempotency_key` | durable generation `Job` | `human_gate_missing`, `provider_binding_mismatch` |
| `QueryOperators` | operator ID or page query | `Operator` or stable page | common query errors |
| `QueryTransformOperations` | operation ID or `song_id,type` page query | `TransformOperation` or stable page | common query errors |
| `QueryActivities` | activity ID or `song_id` page query | `Activity` or stable page | common query errors |
| `QueryWaveform` | `operator_id, asset_id, max_points` | fixed downsampled `Waveform` DTO over canonical 48 kHz frames | `waveform_missing`, `invalid_point_limit` |
| `SubmitQc` | `operator_id, version_id, checks, idempotency_key` | immutable `QcResult` | `human_gate_missing`, `invalid_check_set` |
| `ListPerformerTasks` | `operator_id, state, performer_ref, cursor, limit` | stable page of `PerformerTask` | `human_gate_missing`, `rights_evidence_missing` |

`ImportCompletedAsset` completes a multipart upload when required, verifies the
bound object outside a database transaction, then atomically marks the session
imported and creates a root version with no producing transform plus one
`version_assets` link using role `source`. `CompleteAnalysis` never updates
that input version. `AuthorizedExportIntent` is not a presigned URL and grants
no storage access by itself; HCD-05 authorization and HCD-06 presigning occur
after the application command. `CloseEvalRun` evaluates every declared metric,
coverage, rater, disagreement, and value-domain rule. A failed run closes with
measured results but does not create a passed `eval_evidence` row.

## Errors and failure policy

The application-visible persistence errors are `NotFound`, `ContentConflict`,
`RevisionConflict`, `StateConflict`, `InvalidCursor`, and
`PersistenceUnavailable`. Constraint names are mapped deterministically; raw
SQL, connection URLs, and driver messages do not cross the adapter boundary.
Deadlock/serialization failures roll back and become `PersistenceUnavailable`;
the command/job policy, not the repository, decides whether to retry.

No delete repository method exists for append-only tables. Missing rows return
`None` only from `get`; commands that require a row translate that absence to
`NotFound`.

## Persistence and transaction owner

One application command owns one outer `UnitOfWork`. Creating a job and its
enqueue intent, completing analysis with exactly one output `TrackVersion`,
linking artifacts, and appending the related audit/activity records each commit
atomically. Database commit completes before Redis enqueue, object cleanup, or
provider calls. Failed commands roll back every database write.

## Exact files and commands

Migration/model/repository files and targeted commands are exactly the
`LUN-DB-01` through `LUN-DB-21` rows in execution plan 0003. The accepted
baseline commands are:

```text
uv run alembic -c alembic.ini upgrade head
uv run alembic -c alembic.ini current
uv run pytest tests/internal_app/test_alembic_baseline_bridge.py -q
uv run pytest tests/internal_app/test_unit_of_work.py -q
```

`LUN-DB-06` must converge on the existing `track_versions` table, and
`LUN-DB-08` must map `AnalysisArtifact` to existing `artifact_blobs`; neither
task creates a shadow table.

## Acceptance fixtures

- Fresh empty PostgreSQL database: upgrade to head, assert one linear head and
  every named constraint/index/trigger.
- Existing 001 database: verify the exact baseline object signature, stamp
  0001, upgrade to head, and preserve row counts and hashes.
- A mismatching partial 001 database fails before stamping and changes no row.
- Repository fixtures cover add/idempotent replay/content conflict, missing
  get, stable pagination, optimistic conflict, nested-unit rejection, rollback,
  and append-only update/delete rejection.
- Analysis completion fixture proves one operation creates exactly one output
  version and all artifact links in one transaction.
- Active-version selection rejects a version whose `work_id` is not the target
  song and leaves both song revision and audit history unchanged.
- Version fixtures prove lifecycle lookup/finalize, compatibility-snapshot
  equality, deterministic legacy backfill, and fail-closed unknown legacy shape.
- Upload-session fixtures cover optimistic transition, expiry, single/multipart
  completion, imported idempotency, and no object I/O inside a DB transaction.

## Compatibility and migration

Revision 0001 contains the existing SQL verbatim. A fresh database executes it.
An upgrade database with migration marker `001_phase2_foundation` is
signature-checked before `alembic stamp 0001_phase2_foundation_baseline`.
The bridge never drops, renames, or rewrites existing tables or rows.

Existing DB-API adapters remain supported. New SQLAlchemy repositories use the
same PostgreSQL objects where mapped and may run beside them during the
compatibility period. Removing the DB-API path or the generic aggregate/outbox
tables requires a later ADR and transition test.

## Excluded choices

- A second schema truth outside Alembic after the 0001 bridge.
- Recreating `track_versions`, `transform_operations`, `operation_inputs`,
  `artifact_blobs`, `version_artifacts`, or `eval_evidence` under aliases.
- ORM models in domain/application interfaces, implicit commits, nested units
  of work, cascade deletion of lineage/evidence/audit, and external I/O inside
  a database transaction.
- Fabricated eval thresholds, ratings, coverage, rater counts, or evidence.
