Schema: audio-platform.internal-app-decision/v1
Gate: HCD-07
Status: accepted
Accepted by: Sol (technical owner)
Accepted at: 2026-08-27T19:10:46+06:30
Decision reference: adr/0031-internal-app-api-web.md

# Internal API and web contract

## Exact values

- API prefix is `/api`; JSON uses UTF-8, snake_case keys, RFC 3339 UTC
  timestamps, lowercase 64-character hashes, and string identifiers.
- OpenAPI version is `3.1.0`; application API version is `1.0.0`.
- List query is `limit` from 1 through 100, default 50, plus opaque `cursor`.
  A page is `{"items": [...], "next_cursor": string|null}`.
- Dependency status values in `/api/system/health` are exactly `ready`,
  `unavailable`, `unauthorized`, or `unknown`.
- Mutation requests require `Idempotency-Key`. Any request may supply
  `X-Correlation-ID`; each supplied value is visible ASCII from 1 through 128
  characters. The server generates a correlation ID when that header is absent
  but never generates an idempotency key for a write.
- Long operations return HTTP 202 and
  `{"job_id": string, "state": "queued", "correlation_id": string}`.
- The checked-in OpenAPI source is `apps/ops-api/openapi.json`; the generated
  client is `apps/ops-web/src/api/generated.ts`.

Common resource DTOs are fixed to these transport fields:

```text
Operator: id, handle, display_name, role, disabled, revision, created_at, updated_at
Song: id, title, status, revision, active_version_id, created_by, created_at, updated_at
Waveform: asset_id, sample_rate_hz, frame_stride, min, max
Asset: id, kind, object_uri, content_hash, size_bytes, media_type, sample_rate_hz, frame_count, created_at
VersionAssetLink: role, asset
Version: id, song_id, state, asset_links, created_at
VersionNode: version plus input_operation_id
VersionEdge: operation_id, role, input_version_id, output_version_id
Operation: id, type, input_version_ids_by_role, output_version_id, parameters, created_at
Activity: id, song_id, operation_id, kind, actor_id, details, occurred_at
Job: id, kind, queue, state, operation_id, attempt_count, max_attempts, cancel_requested, error, created_at, updated_at
EvalRun: id, spec_id, spec_hash, candidate, dataset_hash, state, objectives, created_at, closed_at
Evidence: spec_id, spec_hash, candidate, run_id, dataset_hash, result_hash, run_ref, passed, created_at
BenchmarkStatus: profile_id, status, evidence_ref, observed_at
ProviderStatus: provider_id, configured, evidence_status, model_bindings
StorageStatus: endpoint_fingerprint, asset_bucket, artifact_bucket, capabilities
QcResult: id, version_id, checks, submitted_by, created_at
PerformerTask: id, song_id, performer_id, state, due_at, created_at, updated_at
```

`Version.asset_links` is a list of `VersionAssetLink`, so the version detail
route supplies asset metadata. Waveform is fetched only from its explicit
downsampled endpoint. Nullable fields are explicitly JSON `null`.
`BenchmarkStatus.status` is
`passed`, `failed`, or `unknown`; missing evidence always produces `unknown`.
Each upload `requests` entry is `part_number|null, method, url, headers`; each
`completed_parts` entry is `part_number, etag, size_bytes`, sorted by unique
part number. Single uploads use one request with null part number and send an
empty completed-parts list to import.

## Interfaces and states

The exact route inventory is:

| Method and path | Request | Success |
| --- | --- | --- |
| `GET /api/status` | none | 200 `{"status":"ok","version":string}` |
| `GET /api/system/health` | none | 200 or 503 `{"status":"ready"|"degraded","dependencies":{"postgres":status,"redis":status,"object_storage":status,"worker":status}}` |
| `GET /api/system/providers` | none | 200 `{"items":[ProviderStatus]}`; reads configuration/evidence only and calls no provider |
| `GET /api/system/storage` | none | 200 `StorageStatus`; contains no endpoint URL, credential, or secret bucket configuration |
| `POST /api/songs` | `title` | 201 `Song` |
| `GET /api/songs` | page query | 200 `Page[Song]` |
| `GET /api/songs/{song_id}` | none | 200 `Song` |
| `POST /api/assets/upload-sessions` | `song_id, filename, media_type, size_bytes, content_hash, multipart` | 201 `upload_id, mode, object_uri, requests, expires_at, part_size, max_parts`; requests are exact presigned PUT/part instructions |
| `PUT /api/assets/uploads/{upload_id}` | binary body plus `X-Upload-Token` | 201 single-upload completion metadata; multipart sessions reject this route |
| `PUT /api/assets/uploads/{upload_id}/parts/{part_number}` | binary body plus `X-Upload-Token` | 201 completed-part metadata; bounded fallback when presigned part upload is unavailable |
| `POST /api/assets/imports` | `upload_id, completed_parts` | 201 `{"asset":Asset,"version":Version}` |
| `GET /api/assets/{asset_id}` | none | 200 `Asset` without host-local source paths |
| `GET /api/assets/{asset_id}/download` | optional single `Range: bytes=start-end` | 200 full bytes or 206 bounded bytes with `Content-Range` |
| `GET /api/assets/{asset_id}/analysis` | none | 200 `{"asset_id":string,"items":[object]}`; unavailable payloads remain metadata-only |
| `GET /api/assets/{asset_id}/waveform` | `max_points` from 32 through 4000, default 2000 | 200 `Waveform` |
| `POST /api/analysis` | `song_id, input_version_id, analyzer_kind, parameters` | 202 job receipt |
| `GET /api/jobs` | page query plus optional `state,kind` | 200 `Page[Job]` |
| `GET /api/jobs/{job_id}` | none | 200 `Job` |
| `POST /api/jobs/{job_id}/cancel` | `reason` | 200 `Job` |
| `POST /api/jobs/{job_id}/retry` | `reason` | 202 job receipt |
| `GET /api/songs/{song_id}/versions` | none | 200 `{"nodes":[VersionNode],"edges":[VersionEdge],"active_version_id":string|null}` |
| `GET /api/versions/{version_id}` | none | 200 `Version` |
| `POST /api/songs/{song_id}/versions/{version_id}/select` | `expected_song_revision` | 200 `Song` |
| `POST /api/versions/{version_id}/finalize` | `expected_state` | 200 `Version` |
| `POST /api/versions/{version_id}/exports` | `asset_role, disposition` | 200 `asset_id, download_url, expires_at` |
| `POST /api/versions/{version_id}/diagnosis` | `policy_id` | 200 `version_id, claims, evidence_refs, limitations` |
| `POST /api/eval/runs` | `spec_id, spec_hash, candidate, dataset_hash` | 201 `EvalRun` |
| `GET /api/eval/runs` | page query plus optional `state` | 200 `Page[EvalRun]` |
| `GET /api/eval/runs/{run_id}` | none | 200 `EvalRun` |
| `POST /api/eval/runs/{run_id}/close` | `expected_state` | 200 `EvalRun` |
| `POST /api/eval/runs/{run_id}/ratings` | `item_id, metric_id, value` | 201 `rating_id, run_id, item_id, metric_id, rater_id, created_at` |
| `GET /api/evidence` | page query plus `spec_id,candidate` filters | 200 `Page[Evidence]` |
| `GET /api/evidence/{run_id}` | `spec_id,spec_hash,candidate` query | 200 `Evidence` |
| `POST /api/evidence/{run_id}/exports` | exact evidence key in body | 200 `content_hash, download_url, expires_at` |
| `GET /api/benchmarks` | page query | 200 `Page[BenchmarkStatus]` |
| `GET /api/benchmarks/{profile_id}` | none | 200 `BenchmarkStatus` |
| `POST /api/generation` | `song_id, use_case, provider_id, model_id, evidence_key, parameters` | 202 job receipt |
| `GET /api/operators` | page query plus optional `role,disabled` | 200 `Page[Operator]` |
| `GET /api/operators/{operator_id}` | none | 200 `Operator` |
| `GET /api/operations` | page query plus optional `song_id,type` | 200 `Page[Operation]` |
| `GET /api/operations/{operation_id}` | none | 200 `Operation` |
| `GET /api/activities` | page query plus required `song_id` | 200 `Page[Activity]` |
| `GET /api/activities/{activity_id}` | none | 200 `Activity` |
| `POST /api/qc` | `version_id, checks` | 201 `QcResult` |
| `GET /api/performers/tasks` | page query plus optional `state,performer_id` | 200 `Page[PerformerTask]` |
| `GET /api/performance-orders` | page query plus optional `version_id,state` | 200 `Page[PerformanceOrder]` |
| `GET /api/performance-orders/{order_id}` | none | 200 `PerformanceOrder` |
| `POST /api/performance-orders` | `version_id, assignments, performer_task_id?` | 201 `PerformanceOrder` |
| `POST /api/performance-orders/{order_id}/transition` | `next_state, expected_revision` | 200 `PerformanceOrder` |

Generation, QC, and performer routes are registered in the intranet console so
operators can inspect their state and receive deterministic capability errors.
Provider-backed generation, QC submission, and performer-task creation remain
fail-closed until their corresponding evidence gates are accepted; route
registration itself does not authorize execution or infer evidence.

`POST /api/qc` is exactly `LUN-PH2-03`; `GET /api/performers/tasks` is exactly
`LUN-PH2-06`. Performance-order routes are a bounded intranet recording slice:
they persist explicit human assignments and optimistic state transitions. Clone
or TTS assignments are rejected unless their separate evidence-bound capability
is enabled; no source recommendation is promoted automatically.

The web route map is `/`, `/songs`, `/songs/:songId`, `/jobs`, `/jobs/:jobId`,
`/operators`, `/operators/:operatorId`, `/operations`,
`/operations/:operationId`, `/activities`, `/eval`, `/evidence`,
`/benchmarks`, `/generation`, `/qc`, `/performers`, and
`/performance-orders`. Gated routes are not
registered before their gate-specific client snapshot exists.

`apps/ops-web/src/app/routes.tsx` uses one deterministic eager
`import.meta.glob('../features/**/*.tsx')` registry and selects only modules
that export a `route` descriptor. WEB-02 owns that registry once. Each later
page exports its own fixed path descriptor from its feature file, so adding a
page requires no shared `App.tsx` or route-registry edit. Components such as
Waveform and VersionDag export no route descriptor.

Every async page/component has exactly `idle`, `loading`, `ready`, `empty`,
`error`, and `forbidden` render states. Mutations additionally have
`submitting` and `succeeded`; a repeated submit reuses the same idempotency key
until the user changes inputs or dismisses the result.

Version DAG rejects duplicate node IDs, missing edge endpoints, self-edges, and
cycles, then lays out nodes by ancestry depth and `(created_at,id)`. Waveform
data is `{"asset_id":string,"sample_rate_hz":integer,"frame_stride":integer,
"min":[number],"max":[number]}` with equal arrays and at most 4000 points;
frame positions remain integer 48 kHz canonical frames.

## Errors and failure policy

Errors use
`{"error":{"code":string,"message":string,"request_id":string,
"details":object}}`. Stable mappings are: malformed input/cursor 400
`invalid_request`; absent/invalid identity 401 `unauthenticated`; insufficient
role 403 `forbidden`; missing resource 404 `not_found`; idempotency/content/
revision/state conflict 409 with `idempotency_conflict`, `content_conflict`,
`revision_conflict`, or `state_conflict`; unsupported live capability 422
`capability_unavailable`; rate/queue pressure 429 `temporarily_limited`;
dependency outage 503 `dependency_unavailable`; unexpected fault 500
`internal_error`.

Validation details name fields and rules but contain no input bytes, secrets,
provider response bodies, SQL, or stack traces. The UI preserves the request ID
and safe message, offers retry only for idempotent operations, and never converts
an unknown benchmark/evidence state to success.

## Persistence and transaction owner

Routers own no transactions. Each write calls one application command that owns
one HCD-03 unit of work. Query routes use read-only repository scopes. Download
and upload URLs are authorized by the application/access layer before the
object-store adapter creates them; URL creation is outside the database
transaction. OpenAPI DTOs are transport types and are not persisted.

## Exact files and commands

Files and targeted tests are exactly `LUN-APP-19`, `LUN-API-01` through
`LUN-API-29`, and `LUN-WEB-01` through `LUN-WEB-26` in execution plan 0003. Deterministic commands
are:

```text
uv run python scripts/generate_ops_openapi.py
uv run python scripts/check_ops_openapi.py
pnpm --dir apps/ops-web exec node scripts/generate-api-client.mjs
pnpm --dir apps/ops-web test --run
```

Generation order is app factory, non-generation router registry, OpenAPI
snapshot, TypeScript client. The gated generation extension repeats snapshot
and client generation only after both human gates.

## Acceptance fixtures

- Each API row has one named test file from plan 0003 and verifies exact method,
  path, request, success, auth/audit classification, and error mapping.
- OpenAPI generation runs twice byte-for-byte identically; drift checking fails
  when a route, schema, status, or security requirement differs.
- Client generation runs twice byte-for-byte identically and type-checks every
  route used by its corresponding component.
- UI fixtures cover all common states, stable idempotency keys, forbidden
  behavior, cyclic/missing DAG data, integer waveform alignment, cancelled
  upload, retryable transport failure, and an unknown benchmark.
- No test fixture contains a real token, credential, provider call, rating, or
  raw private audio.

## Compatibility and migration

This API is internal and independent from the current WSGI application. No
existing WSGI path is rebound. DTOs are versioned through the OpenAPI snapshot;
breaking a registered shape requires a new HCD-07 acceptance and regenerated
client in the same ordered task chain. Domain objects remain transport-neutral.

HCD-05 decides identity, authorization, and audit classification. HCD-06 plus
`HUMAN-SW-01` decides which upload/download mechanisms are exposed. Those gates
may restrict or hide a route but may not silently change the transport shape
accepted here.

## Excluded choices

- Public or third-party API stability promises.
- Domain logic in Pydantic models or React components.
- Handwritten DTO duplication when generated types exist.
- LocalStorage for credentials, provider secrets in responses, raw object
  streaming through JSON routes, client-side evidence pass inference, and
  registration of human-gated generation/QC/performer surfaces before gates.
