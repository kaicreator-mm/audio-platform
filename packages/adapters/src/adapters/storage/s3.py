"""S3-compatible object-store adapter.

The adapter depends only on the small synchronous client surface below, so the
runtime can inject boto3 or a managed-provider client without importing a
vendor SDK into the domain packages.  S3 lifecycle rules may perform the
eventual TTL cleanup, but ``sweep_expired`` remains available for a crash
recovery job and every deletion is sent to an auditable sink.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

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
NotFoundClassifier = Callable[[Exception], bool]
AuditSink = Callable[[DeletionAudit], None]

PART_SIZE = 16 * 1024 * 1024
MAX_MULTIPART_PARTS = 128
MIN_MULTIPART_SIZE = 32 * 1024 * 1024
MAX_OBJECT_SIZE = 2 * 1024 * 1024 * 1024


class S3Client(Protocol):
    """The synchronous subset used by :class:`S3ObjectStore`."""

    def put_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def get_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def head_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def delete_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def list_objects_v2(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def list_object_versions(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def copy_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def generate_presigned_url(self, **kwargs: Any) -> str: ...

    def create_multipart_upload(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def upload_part(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def complete_multipart_upload(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def abort_multipart_upload(self, **kwargs: Any) -> Mapping[str, Any]: ...


class S3ObjectStore(ManagedObjectStore):
    """Policy-aware S3-compatible implementation of ``ObjectStore``."""

    def __init__(
        self,
        client: S3Client,
        *,
        policies: Mapping[str, BucketPolicy] | None = None,
        clock: Clock | None = None,
        audit_sink: AuditSink | None = None,
        not_found: NotFoundClassifier | None = None,
    ) -> None:
        self._client = client
        configured = policies or {
            INGESTION.name: INGESTION,
            PRIMARY.name: PRIMARY,
            ARTIFACTS.name: ARTIFACTS,
            TRAINING_POOL.name: TRAINING_POOL,
        }
        self._policies = dict(configured)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._audit_sink = audit_sink
        self._audit: list[DeletionAudit] = []
        self._not_found = not_found or self._default_not_found
        self._multipart_uploads: dict[str, dict[str, Any]] = {}

    def put(
        self,
        bucket: str,
        key: str,
        data: bytes,
        *,
        media_type: str = "application/octet-stream",
    ) -> str:
        policy = self._policy(bucket)
        self._validate_key(bucket, key)
        if not isinstance(data, bytes):
            raise TypeError("object data must be bytes")
        if not isinstance(media_type, str) or not media_type:
            raise ValueError("media_type must be non-empty")
        _validate_size(len(data))
        object_hash = hashlib.sha256(data).hexdigest()
        prior = self._head(bucket, key)
        if prior is not None:
            prior_hash = self._metadata_hash(prior)
            prior_size = prior.get("ContentLength")
            if prior_hash == object_hash and (
                prior_size is None or (isinstance(prior_size, int) and prior_size == len(data))
            ):
                return self.uri(bucket, key)
            if policy.versioned:
                raise ObjectConflict(
                    f"versioned object {bucket}/{key} already contains different bytes"
                )
            if policy.audit_deletions:
                self._record(
                    bucket=bucket,
                    key=key,
                    object_hash=prior_hash,
                    reason="replaced",
                )

        created_at = self._now()
        expires_at = (
            created_at + timedelta(seconds=policy.ttl_seconds)
            if policy.ttl_seconds is not None
            else None
        )
        metadata = {
            "sha256": object_hash,
            "content-length": str(len(data)),
            "created-at": self._required_timestamp(created_at),
        }
        if expires_at is not None:
            metadata["expires-at"] = self._required_timestamp(expires_at)
        self._client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            Metadata=metadata,
            ContentType=media_type,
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
        """Upload a local file without materializing the whole body in memory."""

        selected = Path(path) if isinstance(path, (str, Path)) else None
        if selected is None or not selected.is_file():
            raise FileNotFoundError(path)
        policy = self._policy(bucket)
        self._validate_key(bucket, key)
        if not media_type:
            raise ValueError("media_type must be non-empty")
        digest = hashlib.sha256()
        size = 0
        with selected.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
        object_hash = digest.hexdigest()
        _validate_size(size)
        prior = self._head(bucket, key)
        if prior is not None:
            prior_hash = self._metadata_hash(prior)
            if prior_hash == object_hash and int(prior.get("ContentLength", size)) == size:
                return self.uri(bucket, key)
            if policy.versioned:
                raise ObjectConflict(
                    f"versioned object {bucket}/{key} already contains different bytes"
                )
            if policy.audit_deletions:
                self._record(bucket=bucket, key=key, object_hash=prior_hash, reason="replaced")
        created_at = self._now()
        expires_at = (
            created_at + timedelta(seconds=policy.ttl_seconds)
            if policy.ttl_seconds is not None
            else None
        )
        metadata = {
            "sha256": object_hash,
            "created-at": self._required_timestamp(created_at),
        }
        if expires_at is not None:
            # Keep file uploads identical to byte uploads so ingestion TTL
            # sweeps can discover and remove either path.
            metadata["expires-at"] = self._required_timestamp(expires_at)
        with selected.open("rb") as handle:
            self._client.put_object(
                Bucket=bucket,
                Key=key,
                Body=handle,
                Metadata=metadata,
                ContentType=media_type,
                ContentLength=size,
            )
        return self.uri(bucket, key)

    def get(self, bucket: str, key: str) -> bytes:
        self._policy(bucket)
        self._validate_key(bucket, key)
        try:
            response = self._client.get_object(Bucket=bucket, Key=key)
        except Exception as exc:
            if self._not_found(exc):
                raise ObjectNotFound(f"object {bucket}/{key} was not found") from exc
            raise
        body = response.get("Body")
        if isinstance(body, bytes):
            data = body
        elif isinstance(body, bytearray):
            data = bytes(body)
        elif body is not None and hasattr(body, "read"):
            data = body.read()
        else:
            raise TypeError("S3 get_object response Body must be bytes or a readable stream")
        if not isinstance(data, bytes):
            raise TypeError("S3 get_object response Body stream must return bytes")
        expected_hash = self._metadata_hash(response)
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise ObjectIntegrityError(
                f"S3 object {bucket}/{key} failed its sha256 integrity check"
            )
        return data

    def iter_bytes(
        self, bucket: str, key: str, *, chunk_size: int = 1024 * 1024
    ) -> Iterator[bytes]:
        """Stream an immutable object while checking its declared hash."""

        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        metadata = self.head(bucket, key)
        try:
            response = self._client.get_object(Bucket=bucket, Key=key)
        except Exception as exc:
            if self._not_found(exc):
                raise ObjectNotFound(f"object {bucket}/{key} was not found") from exc
            raise
        body = response.get("Body")
        if body is None or not hasattr(body, "read"):
            # Small injected test clients may return bytes instead of a stream.
            data = self._read_body(response)
            if hashlib.sha256(data).hexdigest() != metadata.content_hash:
                raise ObjectIntegrityError(
                    f"S3 object {bucket}/{key} failed its sha256 integrity check"
                )
            for offset in range(0, len(data), chunk_size):
                yield data[offset : offset + chunk_size]
            return
        digest = hashlib.sha256()
        while chunk := body.read(chunk_size):
            if not isinstance(chunk, bytes):
                raise TypeError("S3 object stream must return bytes")
            digest.update(chunk)
            yield chunk
        if digest.hexdigest() != metadata.content_hash:
            raise ObjectIntegrityError(
                f"S3 object {bucket}/{key} failed its sha256 integrity check"
            )

    def head(self, bucket: str, key: str) -> ObjectMetadata:
        self._policy(bucket)
        self._validate_key(bucket, key)
        response = self._head(bucket, key)
        if response is None:
            raise ObjectNotFound(f"object {bucket}/{key} was not found")
        return self._metadata_value(bucket, key, response)

    def exists(self, bucket: str, key: str) -> bool:
        self._policy(bucket)
        self._validate_key(bucket, key)
        return self._head(bucket, key) is not None

    def _list_objects(self) -> tuple[ObjectMetadata, ...]:
        """List provider metadata without downloading object bodies."""

        result: list[ObjectMetadata] = []
        for bucket in self._policies:
            for key in self._list_keys(bucket):
                try:
                    result.append(self.head(bucket, key))
                except ObjectNotFound:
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
        prior = self._head(destination_bucket, destination_key)
        if prior is not None:
            destination = self._metadata_value(destination_bucket, destination_key, prior)
            if (
                destination.content_hash == expected_hash
                and destination.size_bytes == source.size_bytes
            ):
                return destination
            raise ObjectConflict(
                f"destination object {destination_bucket}/{destination_key} already exists"
            )
        try:
            self._client.copy_object(
                Bucket=destination_bucket,
                Key=destination_key,
                CopySource={"Bucket": source_bucket, "Key": source_key},
                MetadataDirective="COPY",
            )
        except AttributeError as exc:
            raise CapabilityUnavailable("S3 client does not support server-side copy") from exc
        return self.head(destination_bucket, destination_key)

    def get_range(self, bucket: str, key: str, byte_range: ByteRange) -> bytes:
        metadata = self.head(bucket, key)
        if byte_range.end_exclusive > metadata.size_bytes:
            raise ObjectStoreError("byte range extends beyond object end")
        try:
            response = self._client.get_object(
                Bucket=bucket,
                Key=key,
                Range=f"bytes={byte_range.start_inclusive}-{byte_range.end_exclusive - 1}",
            )
        except Exception as exc:
            if self._not_found(exc):
                raise ObjectNotFound(f"object {bucket}/{key} was not found") from exc
            raise
        data = self._read_body(response)
        expected_size = byte_range.end_exclusive - byte_range.start_inclusive
        if len(data) != expected_size:
            raise ObjectStoreError("S3 provider returned an unexpected range length")
        content_range = response.get("ContentRange")
        if content_range is not None and not str(content_range).startswith(
            f"bytes {byte_range.start_inclusive}-{byte_range.end_exclusive - 1}/"
        ):
            raise ObjectStoreError("S3 provider returned an unexpected ContentRange")
        return data

    def read_range(self, bucket: str, key: str, start: int, end: int) -> bytes:
        return self.get_range(bucket, key, ByteRange(start, end))

    def presign_get(self, bucket: str, key: str, expires_seconds: int = 900) -> PresignedRequest:
        self.head(bucket, key)
        return self._presign("get_object", {"Bucket": bucket, "Key": key}, expires_seconds, "GET")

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
        self._validate_key(bucket, key)
        _validate_hash(content_hash)
        _validate_size(size_bytes)
        if not media_type:
            raise ValueError("media_type must be non-empty")
        return self._presign(
            "put_object",
            {
                "Bucket": bucket,
                "Key": key,
                "ContentType": media_type,
                "ContentLength": size_bytes,
                "Metadata": {"sha256": content_hash},
            },
            expires_seconds,
            "PUT",
        )

    def create_multipart(
        self,
        bucket: str,
        key: str,
        content_hash: str,
        size_bytes: int,
        media_type: str,
    ) -> MultipartUpload:
        self._policy(bucket)
        self._validate_key(bucket, key)
        _validate_hash(content_hash)
        _validate_size(size_bytes)
        if size_bytes < MIN_MULTIPART_SIZE:
            raise MultipartConflict("multipart objects must be at least 32 MiB")
        if not media_type:
            raise ValueError("media_type must be non-empty")
        try:
            response = self._client.create_multipart_upload(
                Bucket=bucket,
                Key=key,
                ContentType=media_type,
                Metadata={"sha256": content_hash, "content-length": str(size_bytes)},
            )
        except AttributeError as exc:
            raise CapabilityUnavailable("S3 client does not support multipart uploads") from exc
        multipart_upload_id = response.get("UploadId")
        if not isinstance(multipart_upload_id, str) or not multipart_upload_id:
            raise ObjectStoreError("S3 multipart response omitted UploadId")
        expires_at = self._required_timestamp(self._now() + timedelta(seconds=900))
        self._multipart_uploads[multipart_upload_id] = {
            "bucket": bucket,
            "key": key,
            "content_hash": content_hash,
            "size_bytes": size_bytes,
            "media_type": media_type,
            "expires_at": expires_at,
        }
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
        """Rehydrate provider upload metadata after an API process restart."""

        if not isinstance(multipart_upload_id, str) or not multipart_upload_id:
            raise ValueError("multipart_upload_id must be non-empty")
        self._policy(bucket)
        self._validate_key(bucket, key)
        _validate_hash(content_hash)
        _validate_size(size_bytes)
        if not media_type:
            raise ValueError("media_type must be non-empty")
        prior = self._multipart_uploads.get(multipart_upload_id)
        candidate = {
            "bucket": bucket,
            "key": key,
            "content_hash": content_hash,
            "size_bytes": size_bytes,
            "media_type": media_type,
            "expires_at": expires_at,
        }
        if prior is not None and any(prior.get(name) != value for name, value in candidate.items()):
            raise MultipartConflict("multipart upload metadata changed during recovery")
        self._multipart_uploads[multipart_upload_id] = candidate

    def presign_part(
        self, multipart_upload_id: str, part_number: int, expires_seconds: int = 900
    ) -> PresignedRequest:
        state = self._multipart_state(multipart_upload_id)
        if not 1 <= part_number <= MAX_MULTIPART_PARTS:
            raise MultipartConflict("part number must be between 1 and 128")
        return self._presign(
            "upload_part",
            {
                "Bucket": state["bucket"],
                "Key": state["key"],
                "UploadId": multipart_upload_id,
                "PartNumber": part_number,
            },
            expires_seconds,
            "PUT",
        )

    def upload_part(self, multipart_upload_id: str, part_number: int, data: bytes) -> MultipartPart:
        state = self._multipart_state(multipart_upload_id)
        if not 1 <= part_number <= MAX_MULTIPART_PARTS:
            raise MultipartConflict("part number must be between 1 and 128")
        if not isinstance(data, bytes) or not data or len(data) > PART_SIZE:
            raise MultipartConflict("multipart part must be non-empty and at most 16 MiB")
        try:
            response = self._client.upload_part(
                Bucket=state["bucket"],
                Key=state["key"],
                UploadId=multipart_upload_id,
                PartNumber=part_number,
                Body=data,
            )
        except AttributeError as exc:
            raise CapabilityUnavailable("S3 client does not support multipart parts") from exc
        etag = response.get("ETag")
        if not isinstance(etag, str) or not etag:
            raise ObjectStoreError("S3 multipart response omitted ETag")
        return MultipartPart(part_number=part_number, etag=etag, size_bytes=len(data))

    def complete_multipart(
        self, multipart_upload_id: str, parts: tuple[MultipartPart, ...] | list[MultipartPart]
    ) -> ObjectMetadata:
        state = self._multipart_state(multipart_upload_id)
        normalized = _normalize_parts(parts)
        try:
            response = self._client.complete_multipart_upload(
                Bucket=state["bucket"],
                Key=state["key"],
                UploadId=multipart_upload_id,
                MultipartUpload={
                    "Parts": [
                        {"PartNumber": part.part_number, "ETag": part.etag} for part in normalized
                    ]
                },
            )
        except AttributeError as exc:
            raise CapabilityUnavailable("S3 client does not support multipart completion") from exc
        except Exception as exc:
            if self._not_found(exc):
                raise ObjectNotFound(
                    f"multipart upload {multipart_upload_id!r} was not found"
                ) from exc
            raise MultipartConflict("S3 multipart completion failed") from exc
        metadata = self.head(state["bucket"], state["key"])
        if (
            metadata.size_bytes != state["size_bytes"]
            or metadata.content_hash != state["content_hash"]
        ):
            raise MultipartConflict("multipart final metadata does not match the declaration")
        self._multipart_uploads.pop(multipart_upload_id, None)
        del response
        return metadata

    def abort_multipart(self, multipart_upload_id: str) -> None:
        state = self._multipart_state(multipart_upload_id)
        try:
            self._client.abort_multipart_upload(
                Bucket=state["bucket"], Key=state["key"], UploadId=multipart_upload_id
            )
        except AttributeError as exc:
            raise CapabilityUnavailable("S3 client does not support multipart abort") from exc
        self._multipart_uploads.pop(multipart_upload_id, None)

    def hard_delete(self, bucket: str, key: str) -> None:
        policy = self._policy(bucket)
        self._validate_key(bucket, key)
        prior = self._head(bucket, key)
        if prior is None:
            raise ObjectNotFound(f"object {bucket}/{key} was not found")
        object_hash = self._metadata_hash(prior)
        if policy.versioned:
            self._delete_all_versions(bucket, key)
        else:
            self._client.delete_object(Bucket=bucket, Key=key)
        if policy.audit_deletions:
            self._record(
                bucket=bucket,
                key=key,
                object_hash=object_hash,
                reason="hard_delete",
            )

    def sweep_expired(self, now: object | None = None) -> tuple[DeletionAudit, ...]:
        current = self._coerce_datetime(now) if now is not None else self._now()
        before = len(self._audit)
        for policy in self._policies.values():
            if policy.ttl_seconds is None:
                continue
            for key in self._list_keys(policy.name):
                head = self._head(policy.name, key)
                if head is None:
                    continue
                expires = self._metadata(head).get("expires-at")
                if expires is None or self._coerce_datetime(expires) > current:
                    continue
                try:
                    self.hard_delete(policy.name, key)
                except ObjectNotFound:
                    continue
        return tuple(self._audit[before:])

    def deletion_audit(self) -> tuple[DeletionAudit, ...]:
        return tuple(self._audit)

    def status(self) -> dict[str, object]:
        """Return a redacted backend/capability status without provider calls."""
        endpoint = getattr(self._client, "_endpoint", None)
        endpoint_text = str(endpoint) if endpoint else type(self._client).__name__
        parsed = urlsplit(endpoint_text)
        fingerprint_source = f"{parsed.scheme}://{parsed.hostname or endpoint_text}"
        fingerprint = hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest()[:16]
        names = list(self._policies)
        asset_bucket = names[1] if len(names) > 1 else (names[0] if names else None)
        artifact_bucket = names[2] if len(names) > 2 else (names[-1] if names else None)
        return {
            "backend": "s3-compatible",
            "endpoint_fingerprint": f"s3:{fingerprint}",
            "asset_bucket": asset_bucket,
            "artifact_bucket": artifact_bucket,
            "capabilities": {
                "metadata": "unknown",
                "copy": "unknown",
                "range": "unknown",
                "presign_get": "unknown",
                "presign_put": "unknown",
                "multipart": "unknown",
                "multipart_abort": "unknown",
            },
        }

    def health_check(self) -> str:
        """Probe an existing bucket without creating or mutating any object."""
        bucket = next(iter(self._policies), None)
        if bucket is None:
            return "unavailable"
        try:
            self._client.list_objects_v2(Bucket=bucket, MaxKeys=1)
        except Exception:
            return "unavailable"
        return "ready"

    def uri(self, bucket: str, key: str) -> str:
        self._policy(bucket)
        self._validate_key(bucket, key)
        return f"s3://{bucket}/{key}"

    def _metadata_value(self, bucket: str, key: str, response: Mapping[str, Any]) -> ObjectMetadata:
        content_hash = self._metadata_hash(response)
        raw_size = response.get("ContentLength", response.get("content_length"))
        if not isinstance(raw_size, int) or raw_size < 0:
            raise ObjectStoreError("S3 head response omitted a valid ContentLength")
        raw_etag = response.get("ETag", response.get("etag"))
        etag = raw_etag.strip('"') if isinstance(raw_etag, str) and raw_etag else content_hash
        media_type = response.get("ContentType", response.get("content_type"))
        metadata = self._metadata(response)
        user_metadata = {
            str(name): value
            for name, value in metadata.items()
            if name not in {"sha256", "created-at", "expires-at", "content-length"}
            and isinstance(value, str)
        }
        created_at = metadata.get("created-at")
        return ObjectMetadata(
            uri=self.uri(bucket, key),
            size_bytes=raw_size,
            content_hash=content_hash,
            media_type=media_type if isinstance(media_type, str) and media_type else None,
            etag=etag,
            created_at=created_at if isinstance(created_at, str) else None,
            user_metadata=user_metadata,
        )

    def _presign(
        self,
        method_name: str,
        params: Mapping[str, Any],
        expires_seconds: int,
        method: str,
    ) -> PresignedRequest:
        if not isinstance(expires_seconds, int) or not 1 <= expires_seconds <= 900:
            raise ValueError("presigned URL expiry must be between 1 and 900 seconds")
        try:
            url = self._client.generate_presigned_url(
                ClientMethod=method_name,
                Params=dict(params),
                ExpiresIn=expires_seconds,
            )
        except AttributeError as exc:
            raise CapabilityUnavailable("S3 client does not support presigned requests") from exc
        if not isinstance(url, str) or not url:
            raise ObjectStoreError("S3 presign response omitted a URL")
        headers: dict[str, str] = {}
        content_type = params.get("ContentType")
        if isinstance(content_type, str) and content_type:
            headers["Content-Type"] = content_type
        content_length = params.get("ContentLength")
        if isinstance(content_length, int) and content_length >= 0:
            headers["Content-Length"] = str(content_length)
        metadata = params.get("Metadata")
        if isinstance(metadata, Mapping):
            for name, value in metadata.items():
                if isinstance(name, str) and isinstance(value, str):
                    headers[f"x-amz-meta-{name.lower()}"] = value
        return PresignedRequest(
            method=method,
            url=url,
            headers=headers,
            expires_at=self._required_timestamp(self._now() + timedelta(seconds=expires_seconds)),
        )

    def _policy(self, bucket: str) -> BucketPolicy:
        try:
            return self._policies[bucket]
        except KeyError as exc:
            raise InvalidObjectKey(f"unknown object bucket {bucket!r}") from exc

    @staticmethod
    def _validate_key(bucket: str, key: str) -> None:
        if (
            not isinstance(bucket, str)
            or not bucket
            or bucket.strip() != bucket
            or "/" in bucket
            or "\\" in bucket
            or bucket in (".", "..")
        ):
            raise InvalidObjectKey(f"invalid object bucket {bucket!r}")
        if not isinstance(key, str) or not key or key.strip() != key or "\x00" in key:
            raise InvalidObjectKey("object key must be a non-empty string")
        if "\\" in key:
            raise InvalidObjectKey("object key must use '/' separators")
        if any(part in ("", ".", "..") for part in key.split("/")):
            raise InvalidObjectKey(f"object key contains an unsafe path segment: {key!r}")
        if key.startswith("/"):
            raise InvalidObjectKey(f"object key must be relative: {key!r}")

    def _head(self, bucket: str, key: str) -> Mapping[str, Any] | None:
        try:
            return self._client.head_object(Bucket=bucket, Key=key)
        except Exception as exc:
            if self._not_found(exc):
                return None
            raise

    def _multipart_state(self, multipart_upload_id: str) -> dict[str, Any]:
        try:
            state = self._multipart_uploads[multipart_upload_id]
        except KeyError as exc:
            raise ObjectNotFound(f"multipart upload {multipart_upload_id!r} was not found") from exc
        expires_at = state.get("expires_at")
        if isinstance(expires_at, str) and self._coerce_datetime(expires_at) <= self._now():
            self._multipart_uploads.pop(multipart_upload_id, None)
            raise UploadExpired(f"multipart upload {multipart_upload_id!r} has expired")
        return state

    @staticmethod
    def _read_body(response: Mapping[str, Any]) -> bytes:
        body = response.get("Body")
        if isinstance(body, bytes):
            return body
        if isinstance(body, bytearray):
            return bytes(body)
        if body is not None and hasattr(body, "read"):
            data = body.read()
            if isinstance(data, bytes):
                return data
        raise TypeError("S3 get_object response Body must be bytes or a readable stream")

    @staticmethod
    def _metadata(response: Mapping[str, Any]) -> Mapping[str, Any]:
        metadata = response.get("Metadata", {})
        if not isinstance(metadata, Mapping):
            raise ValueError("S3 object metadata must be a mapping")
        return metadata

    @classmethod
    def _metadata_hash(cls, response: Mapping[str, Any]) -> str:
        value = cls._metadata(response).get("sha256")
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise ValueError("S3 object is missing a valid sha256 metadata value")
        return value

    def _record(self, *, bucket: str, key: str, object_hash: str, reason: str) -> None:
        record = DeletionAudit(
            bucket=bucket,
            key=key,
            object_uri=self.uri(bucket, key),
            object_hash=object_hash,
            deleted_at=self._required_timestamp(self._now()),
            reason=reason,
        )
        self._audit.append(record)
        if self._audit_sink is not None:
            self._audit_sink(record)

    def _list_keys(self, bucket: str) -> tuple[str, ...]:
        keys: list[str] = []
        token: str | None = None
        while True:
            kwargs: dict[str, Any] = {"Bucket": bucket}
            if token:
                kwargs["ContinuationToken"] = token
            response = self._client.list_objects_v2(**kwargs)
            contents = response.get("Contents", ())
            if isinstance(contents, list):
                for item in contents:
                    if isinstance(item, Mapping) and isinstance(item.get("Key"), str):
                        keys.append(item["Key"])
            if not response.get("IsTruncated"):
                break
            next_token = response.get("NextContinuationToken")
            if not isinstance(next_token, str) or next_token == token:
                raise ObjectStoreError(
                    "S3 object listing was truncated without a continuation token"
                )
            token = next_token
        return tuple(keys)

    def _delete_all_versions(self, bucket: str, key: str) -> None:
        versions: list[Mapping[str, Any]] = []
        key_marker: str | None = None
        version_marker: str | None = None
        while True:
            kwargs: dict[str, Any] = {"Bucket": bucket, "Prefix": key}
            if key_marker is not None:
                kwargs["KeyMarker"] = key_marker
            if version_marker is not None:
                kwargs["VersionIdMarker"] = version_marker
            response = self._client.list_object_versions(**kwargs)
            for field in ("Versions", "DeleteMarkers"):
                rows = response.get(field, ())
                if isinstance(rows, list):
                    versions.extend(
                        row for row in rows if isinstance(row, Mapping) and row.get("Key") == key
                    )
            if not response.get("IsTruncated"):
                break
            next_key = response.get("NextKeyMarker")
            next_version = response.get("NextVersionIdMarker")
            if not isinstance(next_key, str) or not isinstance(next_version, str):
                raise ObjectStoreError(
                    "S3 version listing was truncated without continuation markers"
                )
            if (next_key, next_version) == (key_marker, version_marker):
                raise ObjectStoreError("S3 version listing returned a repeated continuation marker")
            key_marker, version_marker = next_key, next_version
        if not versions:
            self._client.delete_object(Bucket=bucket, Key=key)
            return
        for version in versions:
            version_id = version.get("VersionId")
            if isinstance(version_id, str) and version_id:
                self._client.delete_object(Bucket=bucket, Key=key, VersionId=version_id)
            else:
                self._client.delete_object(Bucket=bucket, Key=key)

    def _now(self) -> datetime:
        return self._coerce_datetime(self._clock())

    @staticmethod
    def _required_timestamp(value: datetime) -> str:
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat()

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

    @staticmethod
    def _default_not_found(exc: Exception) -> bool:
        if isinstance(exc, (KeyError, FileNotFoundError)):
            return True
        response = getattr(exc, "response", None)
        if isinstance(response, Mapping):
            error = response.get("Error")
            if isinstance(error, Mapping):
                return str(error.get("Code", "")) in {"404", "NoSuchKey", "NotFound"}
        return False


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
    if numbers != list(range(1, len(numbers) + 1)):
        raise MultipartConflict("multipart parts must be unique and contiguous")
    return normalized
