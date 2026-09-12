Schema: audio-platform.internal-app-decision/v1
Gate: HCD-06
Status: accepted
Accepted by: Repository owner (architecture authority)
Accepted at: 2026-08-27T20:21:15+06:30
Decision reference: adr/0030-internal-app-object-storage.md

# Internal application object-storage contract

## Exact values

Buckets are supplied only by `AUDIO_PLATFORM_S3_ASSET_BUCKET` and
`AUDIO_PLATFORM_S3_ARTIFACT_BUCKET`. Asset keys are
`assets/sha256/{first_two_hex}/{content_hash}`; artifact keys are
`artifacts/sha256/{first_two_hex}/{content_hash}`; isolated upload keys are
`uploads/{upload_id}/{content_hash}`. Keys contain lowercase ASCII path segments
only and never contain operator-supplied filenames, `..`, empty segments, a
leading slash, credentials, or private metadata.

Objects are immutable and content-addressed. `put` may create an absent key or
return the existing object only when size and SHA-256 match. There is no
overwrite method. Presigned URL expiry is 900 seconds. Multipart part size is
16 MiB, multipart minimum object size is 32 MiB, maximum accepted object size is
2 GiB, and maximum part count is 128. The upload-session response may therefore
return the complete bounded set of presigned part instructions.

An orphan is a completed object older than 24 hours whose object URI has no
reference from `assets`, `artifact_blobs`, `version_artifacts`, an unexpired
upload session, a non-terminal job, or an approved pilot manifest. Multipart
uploads and objects younger than 24 hours are never cleanup candidates.

## Interfaces and states

The provider-neutral contract extends the existing `ObjectStore` one capability
per task with these immutable types and signatures:

```text
ObjectMetadata(uri, size_bytes, content_hash, media_type, etag, created_at, user_metadata)
ByteRange(start_inclusive, end_exclusive)
PresignedRequest(method, url, headers, expires_at)
MultipartUpload(upload_id, uri, part_size, max_parts, expires_at)
MultipartPart(part_number, etag, size_bytes)

head(bucket, key) -> ObjectMetadata
exists(bucket, key) -> bool
copy(source_bucket, source_key, destination_bucket, destination_key, expected_hash) -> ObjectMetadata
get_range(bucket, key, byte_range) -> bytes
presign_get(bucket, key, expires_seconds=900) -> PresignedRequest
presign_put(bucket, key, content_hash, size_bytes, media_type, expires_seconds=900) -> PresignedRequest
create_multipart(bucket, key, content_hash, size_bytes, media_type) -> MultipartUpload
presign_part(upload_id, part_number, expires_seconds=900) -> PresignedRequest
complete_multipart(upload_id, parts) -> ObjectMetadata
abort_multipart(upload_id) -> None
```

Capability names are exactly `metadata`, `copy`, `range`, `presign_get`,
`presign_put`, `multipart`, and `multipart_abort`. A capability is exposed only
when `HUMAN-SW-01` records `passed`. Evidence still retains `failed` or `unknown`
for an unsuccessful observation, but the registry cannot accept the overall gate
unless all seven pass; implementation treats either as unavailable and fails closed.

Upload session states are `created`, `uploading`, `completed`, `imported`,
`expired`, and `aborted`. Import requires completed-object metadata to match the
bound key, hash, size, and media type. In-flight states are not orphaned.

Cleanup flow is inventory, dry run, approval, execute, audit. Approval ID is
`cleanup:{inventory_sha256}:{approved_at_utc}` and binds the sorted exact
`bucket/key/content_hash` candidate set. Execute rejects a changed inventory,
expired approval older than 24 hours, any new reference, or a non-admin actor.

## Errors and failure policy

Stable errors are `InvalidObjectKey`, `ObjectNotFound`, `ObjectConflict`,
`ObjectIntegrityError`, `CapabilityUnavailable`, `UploadExpired`,
`MultipartConflict`, `CleanupApprovalRequired`, `CleanupSetChanged`, and
`ObjectStoreUnavailable`. Adapter/provider errors are mapped without response
bodies, credentials, bucket secrets, or presigned query strings.

Range reads reject negative, empty, reversed, or beyond-end ranges. Copy never
falls back to download/re-upload silently. Multipart completion sorts unique
part numbers and verifies total size and final content hash; mismatch aborts
import and retains evidence for explicit cleanup. `hard_delete` is unavailable
to ordinary application commands.

## Persistence and transaction owner

PostgreSQL owns asset/artifact references, upload-session state, cleanup
approval, and append-only deletion audit. Object storage owns bytes. Upload and
provider operations occur outside the database transaction; import first
verifies immutable object metadata, then one application unit of work creates
the asset/link/audit. Cleanup rechecks references in a read transaction before
each deletion and appends audit immediately after observed deletion.

Cleanup approval is the append-only `audit_events` row with action
`object_cleanup.approved`, resource type `orphan_inventory`, resource ID equal
to the approval ID, and details containing only inventory hash, candidate count,
approver, and expiry. Each observed deletion also writes the existing
`object_deletion_audit` row plus action `object_cleanup.deleted`; no mutable
approval table or inferred prefix approval exists.

## Exact files and commands

Files and targeted tests are exactly `LUN-OBJ-01` through `LUN-OBJ-30` and their
dependent APP/API/WEB/OPS rows in plan 0003. Capability observation is only:

```text
uv run pytest tests/internal_app/test_seaweedfs_capability_probe.py -q
uv run python scripts/check_internal_app_gates.py --registry docs/exec-plans/active/0003-internal-app-gates.toml --require HUMAN-SW-01
uv run pytest tests/internal_app/e2e/test_orphan_recovery.py -q
```

The live probe uses one isolated test bucket/key and records the capability
schema; it does not infer results from documentation or version strings.

## Acceptance fixtures

- Filesystem and S3 contract tests cover every signature, metadata field,
  immutable replay/conflict, exact range, and redaction.
- Fake capability matrix independently covers passed, failed, and unknown for
  all seven capabilities and proves unavailable behavior is absent/fail-closed.
- Multipart fixtures cover ordering, duplicate/missing parts, abort, expiry,
  final size/hash mismatch, and safe resume.
- Orphan fixture contains referenced, in-flight, young, manifest-bound, and true
  orphan objects; only the last category enters the approval set.
- Cleanup fixtures prove exact-set hashing, approval expiry, reference recheck,
  dry-run non-mutation, and append-only deletion audit.

## Compatibility and migration

Existing `put/get/hard_delete`, filesystem, S3, retention-policy, and deletion-
audit behavior remains available to current callers. New methods are additive
protocols; no caller is forced to claim a capability. Ordinary internal-app
commands do not receive `hard_delete`. A later transition may narrow the legacy
surface only after caller inventory and compatibility tests.

## Excluded choices

- Assuming SeaweedFS capability from S3 branding or server version.
- Mutable object keys, silent overwrite, client-selected final keys, raw large
  blobs through the API, unbound presigned URLs, cleanup by prefix or age alone,
  cleanup without exact approval/audit, and multipart auto-completion on mismatch.

The repository owner accepts the immutable key, failure, upload, and cleanup
policy. Real endpoint behavior is not inferred: `HUMAN-SW-01` must still record
all seven observed capabilities before presign, multipart, or cleanup-dependent
work is exposed. Failed or unmeasured capabilities remain unavailable.
