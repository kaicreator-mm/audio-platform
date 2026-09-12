"""Logical-to-physical bucket mapping for application composition roots."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any, cast

from .base import (
    ByteRange,
    DeletionAudit,
    ManagedObjectStore,
    MultipartPart,
    MultipartUpload,
    ObjectMetadata,
    PresignedRequest,
)


class BucketMappedObjectStore(ManagedObjectStore):
    """Map stable logical collection names to configured physical buckets."""

    def __init__(self, inner: ManagedObjectStore, mapping: Mapping[str, str]) -> None:
        self.inner = inner
        self.mapping = dict(mapping)
        if not self.mapping or any(not key or not value for key, value in self.mapping.items()):
            raise ValueError("bucket mapping must contain non-empty names")

    def _bucket(self, logical: str) -> str:
        if logical in self.mapping:
            return self.mapping[logical]
        # Object URIs returned by the inner adapter contain the physical
        # bucket. Accepting an already-mapped value keeps read-back and range
        # access provider-neutral without exposing mapping logic to the app.
        if logical in self.mapping.values():
            return logical
        raise ValueError(f"unknown logical bucket {logical!r}")

    def put(
        self, bucket: str, key: str, data: bytes, *, media_type: str = "application/octet-stream"
    ) -> str:
        return self.inner.put(self._bucket(bucket), key, data, media_type=media_type)

    def get(self, bucket: str, key: str) -> bytes:
        return self.inner.get(self._bucket(bucket), key)

    def iter_bytes(
        self, bucket: str, key: str, *, chunk_size: int = 1024 * 1024
    ) -> Iterator[bytes]:
        return self.inner.iter_bytes(self._bucket(bucket), key, chunk_size=chunk_size)

    def put_file(
        self,
        bucket: str,
        key: str,
        path: object,
        *,
        media_type: str = "application/octet-stream",
    ) -> str:
        put_file = getattr(self.inner, "put_file", None)
        if not callable(put_file):
            raise RuntimeError("file upload is unavailable")
        return str(put_file(self._bucket(bucket), key, path, media_type=media_type))

    def hard_delete(self, bucket: str, key: str) -> None:
        self.inner.hard_delete(self._bucket(bucket), key)

    def uri(self, bucket: str, key: str) -> str:
        return self.inner.uri(self._bucket(bucket), key)

    def head(self, bucket: str, key: str) -> ObjectMetadata:
        return self.inner.head(self._bucket(bucket), key)

    def exists(self, bucket: str, key: str) -> bool:
        return self.inner.exists(self._bucket(bucket), key)

    def _list_objects(self) -> tuple[ObjectMetadata, ...]:
        listing = getattr(self.inner, "_list_objects", None)
        if not callable(listing):
            return ()
        return tuple(cast(Any, listing)())

    def copy(
        self,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
        expected_hash: str,
    ) -> ObjectMetadata:
        return self.inner.copy(
            self._bucket(source_bucket),
            source_key,
            self._bucket(destination_bucket),
            destination_key,
            expected_hash,
        )

    def get_range(self, bucket: str, key: str, byte_range: ByteRange) -> bytes:
        return self.inner.get_range(self._bucket(bucket), key, byte_range)

    def presign_get(self, bucket: str, key: str, expires_seconds: int = 900) -> PresignedRequest:
        return self.inner.presign_get(self._bucket(bucket), key, expires_seconds)

    def presign_put(
        self,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
        expires_seconds: int = 900,
    ) -> PresignedRequest:
        return self.inner.presign_put(
            self._bucket(bucket), key, content_hash, size_bytes, media_type, expires_seconds
        )

    def create_multipart(
        self, bucket: str, key: str, content_hash: str, size_bytes: int, media_type: str
    ) -> MultipartUpload:
        return self.inner.create_multipart(
            self._bucket(bucket), key, content_hash, size_bytes, media_type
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
        restore = getattr(self.inner, "restore_multipart", None)
        if not callable(restore):
            raise RuntimeError("multipart recovery is unavailable")
        restore(
            multipart_upload_id,
            bucket=self._bucket(bucket),
            key=key,
            content_hash=content_hash,
            size_bytes=size_bytes,
            media_type=media_type,
            expires_at=expires_at,
        )

    def presign_part(
        self, multipart_upload_id: str, part_number: int, expires_seconds: int = 900
    ) -> PresignedRequest:
        return self.inner.presign_part(multipart_upload_id, part_number, expires_seconds)

    def upload_part(self, multipart_upload_id: str, part_number: int, data: bytes) -> MultipartPart:
        upload = getattr(self.inner, "upload_part", None)
        if not callable(upload):
            raise RuntimeError("multipart part upload is unavailable")
        return cast(MultipartPart, upload(multipart_upload_id, part_number, data))

    def complete_multipart(
        self, multipart_upload_id: str, parts: tuple[MultipartPart, ...] | list[MultipartPart]
    ) -> ObjectMetadata:
        return self.inner.complete_multipart(multipart_upload_id, parts)

    def abort_multipart(self, multipart_upload_id: str) -> None:
        self.inner.abort_multipart(multipart_upload_id)

    def sweep_expired(self, now: object | None = None) -> tuple[DeletionAudit, ...]:
        return self.inner.sweep_expired(now)

    def deletion_audit(self) -> tuple[DeletionAudit, ...]:
        return self.inner.deletion_audit()

    def status(self) -> Mapping[str, Any]:
        status = getattr(self.inner, "status", None)
        value: dict[str, Any] = {"backend": type(self.inner).__name__}
        if callable(status):
            raw = status()
            if isinstance(raw, Mapping):
                value.update(raw)
        value["logical_buckets"] = dict(self.mapping)
        return value

    def health_check(self) -> str:
        check = getattr(self.inner, "health_check", None)
        return str(check()) if callable(check) else "ready"
