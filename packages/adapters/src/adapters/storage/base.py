"""Storage.

Reference audio is analysed and then hard-deleted; only the fingerprint
survives. This is a COPYRIGHT RISK MINIMISATION STRATEGY, not a legal
requirement, and it cannot be guaranteed by a CI check -- CI can at best verify
that some delete call exists in the source. It says nothing about /tmp, worker
caches, object versioning, backups or crash residue.

So it is an infrastructure property: a separate non-versioned ingestion bucket
with a short TTL, worker temp cleanup, a deletion audit trail, and a crash
recovery sweep.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class BucketPolicy:
    name: str
    versioned: bool
    ttl_seconds: int | None
    audit_deletions: bool


INGESTION = BucketPolicy(
    "reference-ingestion", versioned=False, ttl_seconds=3600, audit_deletions=True
)
PRIMARY = BucketPolicy("primary", versioned=True, ttl_seconds=None, audit_deletions=True)
# Computed payloads are immutable and live in their own logical collection so
# retention/cleanup can never accidentally operate on canonical audio bytes.
ARTIFACTS = BucketPolicy("artifacts", versioned=True, ttl_seconds=None, audit_deletions=True)
# Physically separate, because consent tiers cannot be enforced by a column.
TRAINING_POOL = BucketPolicy(
    "training-pool", versioned=True, ttl_seconds=None, audit_deletions=True
)


class ObjectStoreError(RuntimeError):
    """Base error for storage operations that cannot be completed safely."""


class ObjectNotFound(ObjectStoreError, KeyError):
    """The requested object does not exist in the selected bucket."""


class ObjectConflict(ObjectStoreError):
    """A versioned key already identifies different bytes."""


class InvalidObjectKey(ValueError):
    """A bucket/key pair would escape the configured object-store root."""


class ObjectIntegrityError(ObjectStoreError):
    """Object bytes or metadata do not match their immutable content hash."""


class CapabilityUnavailable(ObjectStoreError):
    """The configured backend cannot safely provide a requested capability."""


class UploadExpired(ObjectStoreError):
    """An upload session or multipart upload is no longer valid."""


class MultipartConflict(ObjectStoreError):
    """Multipart parts cannot be completed into the declared immutable object."""


class CleanupApprovalRequired(ObjectStoreError):
    """An orphan cleanup operation has no exact, unexpired approval."""


class CleanupSetChanged(ObjectStoreError):
    """The candidate set changed after an orphan cleanup was approved."""


class ObjectStoreUnavailable(ObjectStoreError):
    """The object-store provider is unavailable or failed closed."""


@dataclass(frozen=True, slots=True)
class ObjectMetadata:
    """Provider-neutral metadata for an immutable object."""

    uri: str
    size_bytes: int
    content_hash: str
    media_type: str | None
    etag: str | None
    created_at: str | None
    user_metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ByteRange:
    """A half-open byte range ``[start_inclusive, end_exclusive)``."""

    start_inclusive: int
    end_exclusive: int

    def __post_init__(self) -> None:
        if self.start_inclusive < 0:
            raise ValueError("byte range start must be non-negative")
        if self.end_exclusive <= self.start_inclusive:
            raise ValueError("byte range must be non-empty and ordered")


@dataclass(frozen=True, slots=True)
class PresignedRequest:
    """A short-lived, provider-generated transfer request."""

    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    expires_at: str | None = None


@dataclass(frozen=True, slots=True)
class MultipartUpload:
    """Provider-neutral multipart upload session details.

    ``multipart_upload_id`` is the provider's upload identity and is distinct
    from the platform ``upload_sessions.id``.
    """

    multipart_upload_id: str
    uri: str
    part_size: int
    max_parts: int
    expires_at: str | None


@dataclass(frozen=True, slots=True)
class MultipartPart:
    """One completed multipart part, bound to its size and provider ETag."""

    part_number: int
    etag: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class DeletionAudit:
    """Durable record of a hard deletion or ingestion replacement."""

    bucket: str
    key: str
    object_uri: str
    object_hash: str
    deleted_at: str
    reason: str


class ObjectStore(Protocol):
    def put(
        self, bucket: str, key: str, data: bytes, *, media_type: str = "application/octet-stream"
    ) -> str: ...
    def put_file(
        self, bucket: str, key: str, path: object, *, media_type: str = "application/octet-stream"
    ) -> str: ...
    def get(self, bucket: str, key: str) -> bytes: ...
    def iter_bytes(
        self, bucket: str, key: str, *, chunk_size: int = 1024 * 1024
    ) -> Iterator[bytes]: ...
    def hard_delete(self, bucket: str, key: str) -> None: ...
    def uri(self, bucket: str, key: str) -> str: ...
    def head(self, bucket: str, key: str) -> ObjectMetadata: ...
    def exists(self, bucket: str, key: str) -> bool: ...
    def copy(
        self,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
        expected_hash: str,
    ) -> ObjectMetadata: ...
    def get_range(self, bucket: str, key: str, byte_range: ByteRange) -> bytes: ...
    def presign_get(
        self, bucket: str, key: str, expires_seconds: int = 900
    ) -> PresignedRequest: ...
    def presign_put(
        self,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
        expires_seconds: int = 900,
    ) -> PresignedRequest: ...
    def create_multipart(
        self,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
    ) -> MultipartUpload: ...
    def restore_multipart(
        self,
        multipart_upload_id: str,
        *,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
        expires_at: str | None,
    ) -> None: ...
    def presign_part(
        self, multipart_upload_id: str, part_number: int, expires_seconds: int = 900
    ) -> PresignedRequest: ...
    def complete_multipart(
        self, multipart_upload_id: str, parts: tuple[MultipartPart, ...] | list[MultipartPart]
    ) -> ObjectMetadata: ...
    def abort_multipart(self, multipart_upload_id: str) -> None: ...


class ManagedObjectStore(ObjectStore, Protocol):
    """Object store with the lifecycle controls required by the storage ADR."""

    def sweep_expired(self, now: object | None = None) -> tuple[DeletionAudit, ...]: ...

    def deletion_audit(self) -> tuple[DeletionAudit, ...]: ...
