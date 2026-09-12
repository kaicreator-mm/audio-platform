"""A safe local object-store implementation for development and contract tests.

The production deployment may replace this class with an S3-compatible client;
the behaviour is intentionally expressed in the adapter contract so that a
provider cannot quietly merge the short-lived ingestion bucket with a
versioned bucket.  This backend is not a production durability claim: callers
still need managed storage, backups and recovery objectives before deployment.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import tempfile
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from .base import (
    ARTIFACTS,
    INGESTION,
    PRIMARY,
    TRAINING_POOL,
    BucketPolicy,
    ByteRange,
    CapabilityUnavailable,
    DeletionAudit,
    InvalidObjectKey,
    ManagedObjectStore,
    MultipartConflict,
    MultipartPart,
    MultipartUpload,
    ObjectConflict,
    ObjectIntegrityError,
    ObjectMetadata,
    ObjectNotFound,
    ObjectStoreError,
    PresignedRequest,
    UploadExpired,
)

Clock = Callable[[], datetime]

PART_SIZE = 16 * 1024 * 1024
MAX_MULTIPART_PARTS = 128
MIN_MULTIPART_SIZE = 32 * 1024 * 1024
MAX_OBJECT_SIZE = 2 * 1024 * 1024 * 1024


class FilesystemObjectStore(ManagedObjectStore):
    """Store objects below a confined root with policy-aware lifecycle rules."""

    _AUDIT_FILE = "_deletion-audit.jsonl"
    _MULTIPART_STATE_FILE = "state.json"
    _MULTIPART_PARTS_DIR = "parts"

    def __init__(
        self,
        root: Path,
        *,
        policies: Mapping[str, BucketPolicy] | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        configured = policies or {
            INGESTION.name: INGESTION,
            PRIMARY.name: PRIMARY,
            ARTIFACTS.name: ARTIFACTS,
            TRAINING_POOL.name: TRAINING_POOL,
        }
        self._policies = dict(configured)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._audit_path = self._root / self._AUDIT_FILE
        # Multipart metadata and part bytes live below the confined root.  The
        # in-memory map is only a cache; persisting both lets a fresh API
        # process rehydrate an upload from the durable upload-session row.
        self._multipart_root = self._root / "_multipart"
        self._multipart_root.mkdir(parents=True, exist_ok=True)
        self._multipart_uploads: dict[str, dict[str, Any]] = {}

    @property
    def root(self) -> Path:
        """The confined root, exposed for diagnostics but never for key joins."""
        return self._root

    def put(
        self,
        bucket: str,
        key: str,
        data: bytes,
        *,
        media_type: str = "application/octet-stream",
    ) -> str:
        policy = self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        if not isinstance(data, bytes):
            raise TypeError("object data must be bytes")
        if not isinstance(media_type, str) or not media_type:
            raise ValueError("media_type must be non-empty")
        _validate_size(len(data))

        path = self._path(bucket, key)
        metadata_path = self._metadata_path(path)
        object_hash = hashlib.sha256(data).hexdigest()
        if path.exists():
            prior = self._read_metadata(metadata_path, bucket, key)
            prior_size = prior.get("size_bytes", path.stat().st_size)
            if (
                self._metadata_hash(prior) == object_hash
                and isinstance(prior_size, int)
                and not isinstance(prior_size, bool)
                and prior_size == len(data)
                and path.stat().st_size == len(data)
            ):
                return self.uri(bucket, key)
            if policy.versioned:
                raise ObjectConflict(
                    f"versioned object {bucket}/{key!s} already contains different bytes"
                )
            if policy.audit_deletions:
                self._append_audit(
                    DeletionAudit(
                        bucket=bucket,
                        key=key,
                        object_uri=self.uri(bucket, key),
                        object_hash=self._metadata_hash(prior),
                        deleted_at=self._required_timestamp(self._now()),
                        reason="replaced",
                    )
                )

        created_at = self._now()
        expires_at = (
            created_at + timedelta(seconds=policy.ttl_seconds)
            if policy.ttl_seconds is not None
            else None
        )
        metadata = {
            "bucket": bucket,
            "key": key,
            "object_hash": object_hash,
            "size_bytes": len(data),
            "created_at": self._timestamp(created_at),
            "expires_at": self._timestamp(expires_at) if expires_at else None,
            "versioned": policy.versioned,
            "media_type": media_type,
            "etag": object_hash,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, data)
        self._atomic_write(
            metadata_path,
            json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        )
        return self.uri(bucket, key)

    def put_file(
        self,
        bucket: str,
        key: str,
        path: object,
        *,
        media_type: str = "application/octet-stream",
    ) -> str:
        """Persist a local file using the same immutable checks as ``put``."""

        selected = Path(path) if isinstance(path, (str, os.PathLike)) else None
        if selected is None or not selected.is_file():
            raise FileNotFoundError(path)
        if not isinstance(media_type, str) or not media_type:
            raise ValueError("media_type must be non-empty")
        policy = self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        size_bytes, object_hash = self._file_digest(selected)
        if size_bytes > MAX_OBJECT_SIZE:
            raise ObjectStoreError("object exceeds the configured maximum size")
        target = self._path(bucket, key)
        metadata_path = self._metadata_path(target)
        if target.exists():
            prior = self._read_metadata(metadata_path, bucket, key)
            prior_hash = self._metadata_hash(prior)
            if prior_hash == object_hash and target.stat().st_size == size_bytes:
                return self.uri(bucket, key)
            if policy.versioned:
                raise ObjectConflict(
                    f"versioned object {bucket}/{key!s} already contains different bytes"
                )
            if policy.audit_deletions:
                self._append_audit(
                    DeletionAudit(
                        bucket=bucket,
                        key=key,
                        object_uri=self.uri(bucket, key),
                        object_hash=prior_hash,
                        deleted_at=self._required_timestamp(self._now()),
                        reason="replaced",
                    )
                )
        created_at = self._now()
        expires_at = (
            created_at + timedelta(seconds=policy.ttl_seconds)
            if policy.ttl_seconds is not None
            else None
        )
        metadata = {
            "bucket": bucket,
            "key": key,
            "object_hash": object_hash,
            "size_bytes": size_bytes,
            "created_at": self._timestamp(created_at),
            "expires_at": self._timestamp(expires_at) if expires_at else None,
            "versioned": policy.versioned,
            "media_type": media_type,
            "etag": object_hash,
        }
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                temporary = Path(handle.name)
                with selected.open("rb") as source:
                    shutil.copyfileobj(source, handle, length=1024 * 1024)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
            temporary = None
            self._atomic_write(
                metadata_path,
                json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            )
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return self.uri(bucket, key)

    def get(self, bucket: str, key: str) -> bytes:
        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        path = self._path(bucket, key)
        metadata_path = self._metadata_path(path)
        if not path.is_file():
            raise ObjectNotFound(f"object {bucket}/{key} was not found")
        data = path.read_bytes()
        expected_hash = self._metadata_hash(self._read_metadata(metadata_path, bucket, key))
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise ObjectIntegrityError(f"object {bucket}/{key} failed its sha256 integrity check")
        return data

    def iter_bytes(
        self, bucket: str, key: str, *, chunk_size: int = 1024 * 1024
    ) -> Iterator[bytes]:
        """Yield verified object bytes in bounded chunks."""

        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        metadata = self.head(bucket, key)
        path = self._path(bucket, key)
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(chunk_size):
                digest.update(chunk)
                yield chunk
        if digest.hexdigest() != metadata.content_hash:
            raise ObjectIntegrityError(f"object {bucket}/{key} failed its sha256 integrity check")

    def head(self, bucket: str, key: str) -> ObjectMetadata:
        """Return immutable metadata without reading the object body."""
        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        path = self._path(bucket, key)
        metadata = self._read_metadata(self._metadata_path(path), bucket, key)
        if not path.is_file():
            raise ObjectNotFound(f"object {bucket}/{key} was not found")
        content_hash = self._metadata_hash(metadata)
        return ObjectMetadata(
            uri=self.uri(bucket, key),
            size_bytes=path.stat().st_size,
            content_hash=content_hash,
            media_type=_optional_string(metadata.get("media_type"), "application/octet-stream"),
            etag=_optional_string(metadata.get("etag"), content_hash),
            created_at=_optional_string(metadata.get("created_at")),
            user_metadata=_string_metadata(metadata.get("user_metadata")),
        )

    def exists(self, bucket: str, key: str) -> bool:
        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        return (
            self._path(bucket, key).is_file()
            and self._metadata_path(self._path(bucket, key)).is_file()
        )

    def _list_objects(self) -> tuple[ObjectMetadata, ...]:
        """List verified objects for read-only inventory/cleanup tooling."""

        result: list[ObjectMetadata] = []
        for policy in self._policies.values():
            bucket_root = self._root / policy.name
            if not bucket_root.is_dir():
                continue
            for metadata_path in bucket_root.rglob("*.meta.json"):
                object_name = metadata_path.name.removesuffix(".meta.json")
                object_path = metadata_path.with_name(object_name)
                if not object_path.is_file():
                    continue
                key = object_path.relative_to(bucket_root).as_posix()
                try:
                    result.append(self.head(policy.name, key))
                except (ObjectStoreError, OSError, ValueError):
                    # Inventory never treats an unverifiable sidecar as a
                    # candidate; an operator can inspect it separately.
                    continue
        return tuple(sorted(result, key=lambda item: item.uri))

    def copy(
        self,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
        expected_hash: str,
    ) -> ObjectMetadata:
        source = self.head(source_bucket, source_key)
        if source.content_hash != expected_hash:
            raise ObjectIntegrityError("source object hash does not match expected_hash")
        destination_exists = self.exists(destination_bucket, destination_key)
        if destination_exists:
            destination = self.head(destination_bucket, destination_key)
            if (
                destination.content_hash == expected_hash
                and destination.size_bytes == source.size_bytes
            ):
                return destination
            raise ObjectConflict(
                f"destination object {destination_bucket}/{destination_key} already exists"
            )
        # Reuse the verified source path so a large immutable object is copied
        # in bounded chunks instead of being materialized through ``get``.
        self.put_file(
            destination_bucket,
            destination_key,
            self._path(source_bucket, source_key),
            media_type=source.media_type or "application/octet-stream",
        )
        return self.head(destination_bucket, destination_key)

    def get_range(self, bucket: str, key: str, byte_range: ByteRange) -> bytes:
        metadata = self.head(bucket, key)
        if byte_range.end_exclusive > metadata.size_bytes:
            raise ObjectStoreError("byte range extends beyond object end")
        path = self._path(bucket, key)
        with path.open("rb") as handle:
            handle.seek(byte_range.start_inclusive)
            data = handle.read(byte_range.end_exclusive - byte_range.start_inclusive)
        if len(data) != byte_range.end_exclusive - byte_range.start_inclusive:
            raise ObjectStoreError("object changed while reading byte range")
        return data

    # Compatibility helper for callers that predate the provider-neutral
    # ByteRange value object.  New application code should use get_range.
    def read_range(self, bucket: str, key: str, start: int, end: int) -> bytes:
        return self.get_range(bucket, key, ByteRange(start, end))

    def presign_get(self, bucket: str, key: str, expires_seconds: int = 900) -> PresignedRequest:
        self.head(bucket, key)
        raise CapabilityUnavailable("presign is unavailable for filesystem backend")

    def presign_put(
        self,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
        expires_seconds: int = 900,
    ) -> PresignedRequest:
        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        _validate_hash(content_hash)
        _validate_size(size_bytes)
        if not media_type:
            raise ValueError("media_type must be non-empty")
        raise CapabilityUnavailable("presign is unavailable for filesystem backend")

    def create_multipart(
        self,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
    ) -> MultipartUpload:
        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        _validate_hash(content_hash)
        _validate_size(size_bytes)
        if size_bytes < MIN_MULTIPART_SIZE:
            raise MultipartConflict("multipart objects must be at least 32 MiB")
        if not media_type:
            raise ValueError("media_type must be non-empty")
        multipart_upload_id = f"local-{secrets.token_urlsafe(18)}"
        expires_at = self._required_timestamp(self._now() + timedelta(seconds=900))
        self._multipart_uploads[multipart_upload_id] = {
            "bucket": bucket,
            "key": key,
            "content_hash": content_hash,
            "size_bytes": size_bytes,
            "media_type": media_type,
            "expires_at": expires_at,
            "parts": {},
        }
        self._persist_multipart_state(
            multipart_upload_id, self._multipart_uploads[multipart_upload_id]
        )
        return MultipartUpload(
            multipart_upload_id=multipart_upload_id,
            uri=self.uri(bucket, key),
            part_size=PART_SIZE,
            max_parts=MAX_MULTIPART_PARTS,
            expires_at=expires_at,
        )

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
    ) -> None:
        """Rehydrate durable multipart metadata for an idempotent API replay."""

        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        _validate_hash(content_hash)
        _validate_size(size_bytes)
        if not media_type:
            raise ValueError("media_type must be non-empty")
        prior = self._multipart_uploads.get(multipart_upload_id)
        if prior is None:
            prior = self._load_multipart_state(multipart_upload_id)
        candidate = {
            "bucket": bucket,
            "key": key,
            "content_hash": content_hash,
            "size_bytes": size_bytes,
            "media_type": media_type,
            "expires_at": expires_at,
            "parts": (prior or {}).get("parts", {}),
        }
        if prior is not None and any(
            prior.get(name) != value for name, value in candidate.items() if name != "parts"
        ):
            raise MultipartConflict("multipart upload metadata changed during recovery")
        self._multipart_uploads[multipart_upload_id] = candidate
        self._persist_multipart_state(multipart_upload_id, candidate)

    def presign_part(
        self, multipart_upload_id: str, part_number: int, expires_seconds: int = 900
    ) -> PresignedRequest:
        self._multipart_state(multipart_upload_id)
        raise CapabilityUnavailable("presign is unavailable for filesystem backend")

    def upload_part(self, multipart_upload_id: str, part_number: int, data: bytes) -> MultipartPart:
        state = self._multipart_state(multipart_upload_id)
        if not isinstance(part_number, int) or not 1 <= part_number <= MAX_MULTIPART_PARTS:
            raise MultipartConflict("part number must be between 1 and 128")
        if not isinstance(data, bytes) or not data:
            raise MultipartConflict("multipart part must contain non-empty bytes")
        if len(data) > PART_SIZE:
            raise MultipartConflict("multipart part exceeds the 16 MiB part size")
        etag = hashlib.sha256(data).hexdigest()
        part_path = self._part_path(multipart_upload_id, part_number)
        part_path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(part_path, data)
        state["parts"][part_number] = {
            "etag": etag,
            "size_bytes": len(data),
            "path": str(part_path),
        }
        self._persist_multipart_state(multipart_upload_id, state)
        return MultipartPart(part_number=part_number, etag=etag, size_bytes=len(data))

    def complete_multipart(
        self, multipart_upload_id: str, parts: tuple[MultipartPart, ...] | list[MultipartPart]
    ) -> ObjectMetadata:
        state = self._multipart_state(multipart_upload_id)
        normalized = _normalize_parts(parts)
        if not normalized or tuple(part.part_number for part in normalized) != tuple(
            range(1, len(normalized) + 1)
        ):
            raise MultipartConflict("multipart parts must be unique and contiguous")
        stored = state.get("parts")
        if not isinstance(stored, Mapping):
            raise MultipartConflict("multipart part metadata is invalid")
        part_paths: list[Path] = []
        for part in normalized:
            part_state = stored.get(part.part_number)
            if not isinstance(part_state, Mapping):
                raise MultipartConflict("multipart part metadata does not match uploaded bytes")
            stored_size = part_state.get("size_bytes")
            if (
                part_state.get("etag") != part.etag
                or isinstance(stored_size, bool)
                or not isinstance(stored_size, int)
                or stored_size != part.size_bytes
            ):
                raise MultipartConflict("multipart part metadata does not match uploaded bytes")
            part_path = self._part_path(multipart_upload_id, part.part_number)
            if not part_path.is_file() or part_path.stat().st_size != part.size_bytes:
                raise MultipartConflict("multipart part bytes are missing")
            part_paths.append(part_path)

        target = self._path(str(state["bucket"]), str(state["key"]))
        target.parent.mkdir(parents=True, exist_ok=True)
        assembled: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                assembled = Path(handle.name)
                digest = hashlib.sha256()
                total = 0
                for part_path in part_paths:
                    with part_path.open("rb") as part_handle:
                        while chunk := part_handle.read(1024 * 1024):
                            digest.update(chunk)
                            total += len(chunk)
                            handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            declared_size = state.get("size_bytes")
            if (
                isinstance(declared_size, bool)
                or not isinstance(declared_size, int)
                or declared_size < 0
                or total != declared_size
            ):
                raise MultipartConflict("multipart total size does not match the declared size")
            if digest.hexdigest() != state["content_hash"]:
                raise MultipartConflict("multipart final hash does not match the declared hash")
            metadata_uri = self.put_file(
                str(state["bucket"]),
                str(state["key"]),
                assembled,
                media_type=str(state["media_type"]),
            )
            metadata = self.head(str(state["bucket"]), str(state["key"]))
            if metadata.uri != metadata_uri:
                raise ObjectStoreError("multipart object URI changed during completion")
        finally:
            if assembled is not None:
                assembled.unlink(missing_ok=True)
        self._discard_multipart_state(multipart_upload_id)
        return metadata

    def abort_multipart(self, multipart_upload_id: str) -> None:
        self._multipart_state(multipart_upload_id)
        self._discard_multipart_state(multipart_upload_id)

    def hard_delete(self, bucket: str, key: str) -> None:
        policy = self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        path = self._path(bucket, key)
        metadata_path = self._metadata_path(path)
        if not path.is_file():
            raise ObjectNotFound(f"object {bucket}/{key} was not found")
        metadata = self._read_metadata(metadata_path, bucket, key)
        object_hash = self._metadata_hash(metadata)
        path.unlink()
        if metadata_path.exists():
            metadata_path.unlink()
        if policy.audit_deletions:
            self._append_audit(
                DeletionAudit(
                    bucket=bucket,
                    key=key,
                    object_uri=self.uri(bucket, key),
                    object_hash=object_hash,
                    deleted_at=self._required_timestamp(self._now()),
                    reason="hard_delete",
                )
            )

    def sweep_expired(self, now: object | None = None) -> tuple[DeletionAudit, ...]:
        """Delete expired objects and return only audits created by this sweep."""
        current = self._coerce_datetime(now) if now is not None else self._now()
        before = len(self.deletion_audit())
        for policy in self._policies.values():
            if policy.ttl_seconds is None:
                continue
            bucket_root = self._root / policy.name
            if not bucket_root.exists():
                continue
            for metadata_path in bucket_root.rglob("*.meta.json"):
                try:
                    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                    expires_at = self._coerce_datetime(metadata.get("expires_at"))
                    if expires_at > current:
                        continue
                    key = str(metadata["key"])
                    self.hard_delete(policy.name, key)
                except (
                    KeyError,
                    ValueError,
                    json.JSONDecodeError,
                    ObjectNotFound,
                    ObjectStoreError,
                ):
                    # A concurrent cleanup or malformed sidecar is not a reason
                    # to delete a path we cannot positively identify.
                    continue
        return self.deletion_audit()[before:]

    def deletion_audit(self) -> tuple[DeletionAudit, ...]:
        if not self._audit_path.exists():
            return ()
        records: list[DeletionAudit] = []
        for line in self._audit_path.read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            data = json.loads(line)
            records.append(DeletionAudit(**data))
        return tuple(records)

    def status(self) -> dict[str, object]:
        """Return a redacted local backend status for the operations API."""
        return {
            "backend": "filesystem",
            "endpoint_fingerprint": "local-filesystem",
            "asset_bucket": PRIMARY.name,
            "artifact_bucket": ARTIFACTS.name,
            "capabilities": {
                "metadata": "ready",
                "copy": "ready",
                "range": "ready",
                "presign_get": "unknown",
                "presign_put": "unknown",
                "multipart": "unknown",
                "multipart_abort": "unknown",
            },
        }

    def health_check(self) -> str:
        try:
            self._root.mkdir(parents=True, exist_ok=True)
        except OSError:
            return "unavailable"
        return "ready"

    def uri(self, bucket: str, key: str) -> str:
        self._policy(bucket)
        self._validate_bucket(bucket)
        self._validate_key(key)
        return f"filesystem://{bucket}/{key}"

    def _policy(self, bucket: str) -> BucketPolicy:
        try:
            return self._policies[bucket]
        except KeyError as exc:
            raise InvalidObjectKey(f"unknown object bucket {bucket!r}") from exc

    def _path(self, bucket: str, key: str) -> Path:
        path = self._root / bucket / PurePosixPath(key)
        try:
            path.resolve().relative_to(self._root)
        except ValueError as exc:
            raise InvalidObjectKey(f"object key escapes storage root: {key!r}") from exc
        return path

    @staticmethod
    def _metadata_path(path: Path) -> Path:
        return path.with_name(path.name + ".meta.json")

    @staticmethod
    def _file_digest(path: Path) -> tuple[int, str]:
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
        return size, digest.hexdigest()

    def _multipart_dir(self, multipart_upload_id: str) -> Path:
        if (
            not isinstance(multipart_upload_id, str)
            or not multipart_upload_id
            or len(multipart_upload_id) > 256
            or any(
                char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
                for char in multipart_upload_id
            )
        ):
            raise ObjectStoreError("invalid multipart upload id")
        directory = (self._multipart_root / multipart_upload_id).resolve()
        try:
            directory.relative_to(self._root)
        except ValueError as exc:
            raise ObjectStoreError("multipart upload id escapes storage root") from exc
        return directory

    def _part_path(self, multipart_upload_id: str, part_number: int) -> Path:
        if isinstance(part_number, bool) or not isinstance(part_number, int):
            raise MultipartConflict("part number must be an integer")
        if not 1 <= part_number <= MAX_MULTIPART_PARTS:
            raise MultipartConflict("part number must be between 1 and 128")
        path = (
            self._multipart_dir(multipart_upload_id)
            / self._MULTIPART_PARTS_DIR
            / f"{part_number:05d}.part"
        )
        try:
            path.resolve().relative_to(self._root)
        except ValueError as exc:
            raise ObjectStoreError("multipart part path escapes storage root") from exc
        return path

    def _persist_multipart_state(self, multipart_upload_id: str, state: Mapping[str, Any]) -> None:
        directory = self._multipart_dir(multipart_upload_id)
        directory.mkdir(parents=True, exist_ok=True)
        serialized_parts: dict[str, dict[str, Any]] = {}
        raw_parts = state.get("parts", {})
        if not isinstance(raw_parts, Mapping):
            raise ObjectStoreError("multipart state parts are invalid")
        for raw_number, raw_part in raw_parts.items():
            try:
                part_number = int(raw_number)
            except (TypeError, ValueError) as exc:
                raise ObjectStoreError("multipart state part number is invalid") from exc
            if not isinstance(raw_part, Mapping):
                raise ObjectStoreError("multipart state part is invalid")
            part_path = self._part_path(multipart_upload_id, part_number)
            data = raw_part.get("data")
            if isinstance(data, bytes):
                part_path.parent.mkdir(parents=True, exist_ok=True)
                self._atomic_write(part_path, data)
                size_bytes = len(data)
            else:
                stored_path = raw_part.get("path")
                if stored_path is not None:
                    try:
                        if Path(str(stored_path)).resolve() != part_path.resolve():
                            raise ObjectStoreError("multipart state part path is invalid")
                    except OSError as exc:
                        raise ObjectStoreError("multipart state part path is invalid") from exc
                size_bytes = raw_part.get("size_bytes")
                if (
                    isinstance(size_bytes, bool)
                    or not isinstance(size_bytes, int)
                    or size_bytes < 0
                ):
                    raise ObjectStoreError("multipart state part size is invalid")
            etag = raw_part.get("etag")
            if (
                not isinstance(etag, str)
                or len(etag) != 64
                or any(char not in "0123456789abcdef" for char in etag)
            ):
                raise ObjectStoreError("multipart state part etag is invalid")
            serialized_parts[str(part_number)] = {
                "etag": etag,
                "size_bytes": size_bytes,
                "path": f"{self._MULTIPART_PARTS_DIR}/{part_number:05d}.part",
            }
        payload = {
            "bucket": state.get("bucket"),
            "key": state.get("key"),
            "content_hash": state.get("content_hash"),
            "size_bytes": state.get("size_bytes"),
            "media_type": state.get("media_type"),
            "expires_at": state.get("expires_at"),
            "parts": serialized_parts,
        }
        self._atomic_write(
            directory / self._MULTIPART_STATE_FILE,
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        )

    def _load_multipart_state(self, multipart_upload_id: str) -> dict[str, Any] | None:
        directory = self._multipart_dir(multipart_upload_id)
        state_path = directory / self._MULTIPART_STATE_FILE
        if not state_path.is_file():
            return None
        try:
            payload = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ObjectStoreError("multipart state is corrupt") from exc
        if not isinstance(payload, Mapping):
            raise ObjectStoreError("multipart state is corrupt")
        bucket = payload.get("bucket")
        key = payload.get("key")
        content_hash = payload.get("content_hash")
        size_bytes = payload.get("size_bytes")
        media_type = payload.get("media_type")
        if (
            not isinstance(bucket, str)
            or not isinstance(key, str)
            or not isinstance(content_hash, str)
            or not isinstance(media_type, str)
            or isinstance(size_bytes, bool)
            or not isinstance(size_bytes, int)
        ):
            raise ObjectStoreError("multipart state metadata is invalid")
        try:
            self._policy(bucket)
            self._validate_bucket(bucket)
            self._validate_key(key)
            _validate_hash(content_hash)
            _validate_size(size_bytes)
        except (ValueError, ObjectStoreError) as exc:
            raise ObjectStoreError("multipart state metadata is invalid") from exc
        raw_parts = payload.get("parts", {})
        if not isinstance(raw_parts, Mapping):
            raise ObjectStoreError("multipart state parts are invalid")
        expires_at = payload.get("expires_at")
        if expires_at is not None:
            if not isinstance(expires_at, str):
                raise ObjectStoreError("multipart state expiry is invalid")
            try:
                self._coerce_datetime(expires_at)
            except (TypeError, ValueError) as exc:
                raise ObjectStoreError("multipart state expiry is invalid") from exc
        parts: dict[int, dict[str, Any]] = {}
        for raw_number, raw_part in raw_parts.items():
            try:
                part_number = int(raw_number)
            except (TypeError, ValueError) as exc:
                raise ObjectStoreError("multipart state part number is invalid") from exc
            if not isinstance(raw_part, Mapping):
                raise ObjectStoreError("multipart state part is invalid")
            part_path = self._part_path(multipart_upload_id, part_number)
            expected_path = f"{self._MULTIPART_PARTS_DIR}/{part_number:05d}.part"
            if raw_part.get("path") != expected_path:
                raise ObjectStoreError("multipart state part path is invalid")
            etag = raw_part.get("etag")
            part_size = raw_part.get("size_bytes")
            if (
                not isinstance(etag, str)
                or len(etag) != 64
                or any(char not in "0123456789abcdef" for char in etag)
                or isinstance(part_size, bool)
                or not isinstance(part_size, int)
                or part_size <= 0
                or not part_path.is_file()
                or part_path.stat().st_size != part_size
            ):
                raise ObjectStoreError("multipart state part is invalid")
            parts[part_number] = {
                "etag": etag,
                "size_bytes": part_size,
                "path": str(part_path),
            }
        return {
            "bucket": bucket,
            "key": key,
            "content_hash": content_hash,
            "size_bytes": size_bytes,
            "media_type": media_type,
            "expires_at": expires_at,
            "parts": parts,
        }

    def _discard_multipart_state(self, multipart_upload_id: str) -> None:
        self._multipart_uploads.pop(multipart_upload_id, None)
        directory = self._multipart_dir(multipart_upload_id)
        if directory.exists():
            shutil.rmtree(directory, ignore_errors=True)

    @staticmethod
    def _validate_bucket(bucket: str) -> None:
        if (
            not isinstance(bucket, str)
            or not bucket
            or bucket.strip() != bucket
            or "/" in bucket
            or "\\" in bucket
            or bucket in (".", "..")
        ):
            raise InvalidObjectKey(f"invalid object bucket {bucket!r}")

    @staticmethod
    def _validate_key(key: str) -> None:
        if not isinstance(key, str) or not key or key.strip() != key or "\x00" in key:
            raise InvalidObjectKey("object key must be a non-empty string")
        if "\\" in key:
            raise InvalidObjectKey("object key must use '/' separators")
        parts = key.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise InvalidObjectKey(f"object key contains an unsafe path segment: {key!r}")
        if PurePosixPath(key).is_absolute():
            raise InvalidObjectKey(f"object key must be relative: {key!r}")

    @staticmethod
    def _timestamp(value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat()

    @classmethod
    def _required_timestamp(cls, value: datetime) -> str:
        timestamp = cls._timestamp(value)
        assert timestamp is not None
        return timestamp

    @staticmethod
    def _coerce_datetime(value: object) -> datetime:
        if isinstance(value, datetime):
            result = value
        elif isinstance(value, str):
            result = datetime.fromisoformat(value)
        else:
            raise ValueError("timestamp must be an ISO datetime")
        if result.tzinfo is None:
            result = result.replace(tzinfo=UTC)
        return result.astimezone(UTC)

    def _now(self) -> datetime:
        return self._coerce_datetime(self._clock())

    def _multipart_state(self, multipart_upload_id: str) -> dict[str, Any]:
        state = self._multipart_uploads.get(multipart_upload_id)
        if state is None:
            state = self._load_multipart_state(multipart_upload_id)
            if state is None:
                raise ObjectNotFound(f"multipart upload {multipart_upload_id!r} was not found")
            self._multipart_uploads[multipart_upload_id] = state
        expires_at = state.get("expires_at")
        if expires_at is not None:
            if not isinstance(expires_at, str):
                raise MultipartConflict("multipart upload expiry metadata is invalid")
            try:
                expired = self._coerce_datetime(expires_at) <= self._now()
            except (TypeError, ValueError) as exc:
                raise MultipartConflict("multipart upload expiry metadata is invalid") from exc
            if expired:
                self._discard_multipart_state(multipart_upload_id)
                raise UploadExpired(f"multipart upload {multipart_upload_id!r} has expired")
        return state

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temp_path = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)

    @staticmethod
    def _read_metadata(path: Path, bucket: str, key: str) -> dict[str, Any]:
        if not path.is_file():
            raise ObjectNotFound(f"metadata for object {bucket}/{key} was not found")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ObjectNotFound(f"metadata for object {bucket}/{key} is invalid")
        if data.get("bucket") != bucket or data.get("key") != key:
            raise ObjectNotFound(f"metadata does not match object {bucket}/{key}")
        return data

    @staticmethod
    def _metadata_hash(metadata: Mapping[str, Any]) -> str:
        value = metadata.get("object_hash")
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise ObjectStoreError("object metadata is missing a valid sha256 hash")
        return value

    def _append_audit(self, record: DeletionAudit) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        with self._audit_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(
                json.dumps(
                    {
                        "bucket": record.bucket,
                        "key": record.key,
                        "object_uri": record.object_uri,
                        "object_hash": record.object_hash,
                        "deleted_at": record.deleted_at,
                        "reason": record.reason,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )


def _optional_string(value: object, default: str | None = None) -> str | None:
    return value if isinstance(value, str) and value else default


def _string_metadata(value: object) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(item, str)}


def _validate_hash(value: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError("content_hash must be a lowercase SHA-256 hex digest")


def _validate_size(size_bytes: int) -> None:
    if not isinstance(size_bytes, int) or size_bytes < 0 or size_bytes > MAX_OBJECT_SIZE:
        raise ValueError("object size must be between 0 and 2 GiB")


def _normalize_parts(
    parts: tuple[MultipartPart, ...] | list[MultipartPart],
) -> tuple[MultipartPart, ...]:
    normalized = tuple(sorted(parts, key=lambda part: part.part_number))
    if any(
        not isinstance(part, MultipartPart)
        or part.part_number < 1
        or part.part_number > MAX_MULTIPART_PARTS
        or not part.etag
        or part.size_bytes <= 0
        for part in normalized
    ):
        raise MultipartConflict("invalid multipart part metadata")
    numbers = [part.part_number for part in normalized]
    if len(numbers) != len(set(numbers)):
        raise MultipartConflict("multipart part numbers must be unique")
    return normalized
