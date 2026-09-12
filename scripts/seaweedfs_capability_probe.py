"""Run the isolated SeaweedFS S3 capability probe.

The probe is deliberately an operator-run evidence producer.  It exercises
only a generated prefix in one explicitly supplied bucket and writes the
machine-readable HUMAN-SW-01 artifact.  It never prints credentials, signed
URLs, object bytes, or a provider response body.  A capability is ``passed``
only after the corresponding operation and its small integrity assertion
complete; unsupported adapter methods are recorded as ``unknown`` rather than
being inferred from an S3-compatible version string.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from urllib.request import Request, urlopen

from adapters.storage import (
    BucketPolicy,
    ByteRange,
    CapabilityUnavailable,
    ManagedObjectStore,
    MultipartPart,
    S3ObjectStore,
    create_boto3_client,
)

SCHEMA = "audio-platform.seaweedfs-capabilities/v1"
GATE = "HUMAN-SW-01"
CAPABILITIES = (
    "metadata",
    "copy",
    "range",
    "presign_get",
    "presign_put",
    "multipart",
    "multipart_abort",
)
PART_SIZE = 16 * 1024 * 1024
MULTIPART_SIZE = PART_SIZE * 2
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$")


class ProbeError(RuntimeError):
    """An isolated probe could not produce a trustworthy observation."""


RequestBytes = Callable[[str, str, Mapping[str, str], bytes | None], bytes]


def endpoint_fingerprint(endpoint: str) -> str:
    """Return a stable fingerprint without retaining a URL path/query/secret."""

    from urllib.parse import urlsplit

    parsed = urlsplit(endpoint)
    authority = f"{parsed.scheme}://{parsed.hostname or ''}"
    if parsed.port is not None:
        authority += f":{parsed.port}"
    return hashlib.sha256(authority.encode("utf-8")).hexdigest()[:32]


def run_probe(
    store: ManagedObjectStore,
    *,
    bucket: str,
    observed_by: str,
    endpoint_url: str,
    server_version: str = "unknown",
    configuration_fingerprint: str = "unknown",
    key_prefix: str | None = None,
    request_bytes: RequestBytes | None = None,
    observed_at: str | None = None,
) -> dict[str, Any]:
    """Observe all seven capabilities against one generated object prefix.

    ``request_bytes`` is required for meaningful presign observations.  The
    CLI supplies an HTTP implementation; tests can inject a local fake that
    verifies the returned request without contacting a network.
    """

    _validate_identifier(bucket, "bucket")
    _validate_identifier(observed_by, "observed_by")
    prefix = key_prefix or f"probe/{uuid.uuid4().hex}"
    _validate_prefix(prefix)
    root_key = f"{prefix}/source.bin"
    copy_key = f"{prefix}/copy.bin"
    presigned_key = f"{prefix}/presigned.bin"
    multipart_key = f"{prefix}/multipart.bin"
    abort_key = f"{prefix}/aborted.bin"
    payload = b"audio-platform-seaweedfs-probe/v1\x00"
    payload_hash = hashlib.sha256(payload).hexdigest()
    reports: dict[str, dict[str, Any]] = {}
    cleanup_keys = {root_key, copy_key, presigned_key, multipart_key, abort_key}
    cleanup_errors: list[str] = []
    initial_error: Exception | None = None

    try:
        try:
            store.put(bucket, root_key, payload, media_type="application/octet-stream")
        except Exception as exc:  # A prerequisite failure is unknown, not a claim.
            initial_error = exc

        reports["metadata"] = _observe(
            "metadata",
            "head + exists",
            lambda: _metadata_observation(store, bucket, root_key, payload_hash),
            prerequisite=initial_error,
        )
        reports["copy"] = _observe(
            "copy",
            "server-side copy + head",
            lambda: _copy_observation(store, bucket, root_key, copy_key, payload_hash),
            prerequisite=initial_error,
        )
        reports["range"] = _observe(
            "range",
            "bounded get_range",
            lambda: _range_observation(store, bucket, root_key, payload),
            prerequisite=initial_error,
        )
        reports["presign_get"] = _observe(
            "presign_get",
            "presign_get + isolated GET",
            lambda: _presign_get_observation(store, bucket, root_key, payload, request_bytes),
            prerequisite=initial_error,
        )
        reports["presign_put"] = _observe(
            "presign_put",
            "presign_put + isolated PUT + head",
            lambda: _presign_put_observation(store, bucket, presigned_key, payload, request_bytes),
            prerequisite=initial_error,
        )
        reports["multipart"] = _observe(
            "multipart",
            "create + upload parts + complete + head",
            lambda: _multipart_observation(store, bucket, multipart_key),
            prerequisite=initial_error,
        )
        reports["multipart_abort"] = _observe(
            "multipart_abort",
            "create multipart + abort",
            lambda: _multipart_abort_observation(store, bucket, abort_key),
            prerequisite=initial_error,
        )
    finally:
        for key in sorted(cleanup_keys):
            try:
                if store.exists(bucket, key):
                    store.hard_delete(bucket, key)
            except Exception as exc:
                cleanup_errors.append(f"{key}: {_safe_detail(exc)}")

    cleanup_status = "passed" if not cleanup_errors else "failed"
    report = {
        "schema": SCHEMA,
        "gate": GATE,
        "observed_at": observed_at or datetime.now(UTC).isoformat(),
        "observed_by": observed_by,
        "endpoint_fingerprint": endpoint_fingerprint(endpoint_url),
        "server_version": _required_text(server_version, "server_version"),
        "configuration_fingerprint": _required_text(
            configuration_fingerprint, "configuration_fingerprint"
        ),
        "capabilities": reports,
        "cleanup": {
            "status": cleanup_status,
            "bucket": bucket,
            "key_prefix": prefix,
            "keys": sorted(cleanup_keys),
            "errors": cleanup_errors,
        },
    }
    return report


def _metadata_observation(
    store: ManagedObjectStore, bucket: str, key: str, expected_hash: str
) -> str:
    metadata = store.head(bucket, key)
    if not store.exists(bucket, key):
        raise ProbeError("exists returned false after head")
    if metadata.content_hash != expected_hash or metadata.size_bytes <= 0:
        raise ProbeError("metadata did not retain the probe hash and size")
    return f"head/exists passed; size={metadata.size_bytes}; sha256={metadata.content_hash}"


def _copy_observation(
    store: ManagedObjectStore,
    bucket: str,
    source_key: str,
    destination_key: str,
    expected_hash: str,
) -> str:
    metadata = store.copy(bucket, source_key, bucket, destination_key, expected_hash)
    if metadata.content_hash != expected_hash:
        raise ProbeError("copied object hash differs from the source declaration")
    return f"copy passed; sha256={metadata.content_hash}; size={metadata.size_bytes}"


def _range_observation(store: ManagedObjectStore, bucket: str, key: str, expected: bytes) -> str:
    requested = ByteRange(0, min(8, len(expected)))
    observed = store.get_range(bucket, key, requested)
    if observed != expected[: requested.end_exclusive]:
        raise ProbeError("range bytes differed from the source prefix")
    return f"range passed; bytes={len(observed)}"


def _presign_get_observation(
    store: ManagedObjectStore,
    bucket: str,
    key: str,
    expected: bytes,
    request_bytes: RequestBytes | None,
) -> str:
    if request_bytes is None:
        raise CapabilityUnavailable("presigned GET requires an HTTP observation callback")
    signed = store.presign_get(bucket, key)
    observed = request_bytes(signed.method, signed.url, signed.headers, None)
    if observed != expected:
        raise ProbeError("presigned GET returned unexpected bytes")
    return f"presign_get passed; method={signed.method}; bytes={len(observed)}"


def _presign_put_observation(
    store: ManagedObjectStore,
    bucket: str,
    key: str,
    payload: bytes,
    request_bytes: RequestBytes | None,
) -> str:
    if request_bytes is None:
        raise CapabilityUnavailable("presigned PUT requires an HTTP observation callback")
    expected_hash = hashlib.sha256(payload).hexdigest()
    signed = store.presign_put(
        bucket,
        key,
        expected_hash,
        len(payload),
        "application/octet-stream",
    )
    request_bytes(signed.method, signed.url, signed.headers, payload)
    metadata = store.head(bucket, key)
    if metadata.content_hash != expected_hash or metadata.size_bytes != len(payload):
        raise ProbeError("presigned PUT did not produce the declared object")
    return f"presign_put passed; method={signed.method}; size={metadata.size_bytes}"


def _multipart_observation(store: ManagedObjectStore, bucket: str, key: str) -> str:
    payload = (b"seaweedfs-multipart-probe/v1\x00" * ((MULTIPART_SIZE // 29) + 1))[:MULTIPART_SIZE]
    expected_hash = hashlib.sha256(payload).hexdigest()
    upload = store.create_multipart(
        bucket, key, expected_hash, len(payload), "application/octet-stream"
    )
    upload_part = getattr(store, "upload_part", None)
    if not callable(upload_part):
        raise CapabilityUnavailable("direct multipart part upload is unavailable")
    parts: list[MultipartPart] = []
    for part_number in (1, 2):
        part = upload_part(
            upload.multipart_upload_id,
            part_number,
            payload[(part_number - 1) * PART_SIZE : part_number * PART_SIZE],
        )
        if not isinstance(part, MultipartPart):
            raise ProbeError("multipart upload returned invalid part metadata")
        parts.append(part)
    metadata = store.complete_multipart(upload.multipart_upload_id, parts)
    if metadata.content_hash != expected_hash or metadata.size_bytes != len(payload):
        raise ProbeError("multipart completion did not retain the declared hash/size")
    return f"multipart passed; parts={len(parts)}; size={metadata.size_bytes}"


def _multipart_abort_observation(store: ManagedObjectStore, bucket: str, key: str) -> str:
    payload = b"seaweedfs-abort-probe/v1\x00" * 2
    expected_hash = hashlib.sha256(payload).hexdigest()
    upload = store.create_multipart(
        bucket, key, expected_hash, MULTIPART_SIZE, "application/octet-stream"
    )
    store.abort_multipart(upload.multipart_upload_id)
    if store.exists(bucket, key):
        raise ProbeError("aborted multipart upload left a final object")
    return "multipart_abort passed; final object absent"


def _observe(
    capability: str,
    command: str,
    operation: Callable[[], str],
    *,
    prerequisite: Exception | None,
) -> dict[str, Any]:
    if prerequisite is not None:
        return {
            "status": "unknown",
            "command": command,
            "exit_code": 2,
            "evidence": f"prerequisite unavailable: {_safe_detail(prerequisite)}",
        }
    try:
        evidence = operation()
    except (CapabilityUnavailable, AttributeError) as exc:
        return {
            "status": "unknown",
            "command": command,
            "exit_code": 2,
            "evidence": _safe_detail(exc),
        }
    except Exception as exc:
        return {
            "status": "failed",
            "command": command,
            "exit_code": 1,
            "evidence": _safe_detail(exc),
        }
    return {
        "status": "passed",
        "command": command,
        "exit_code": 0,
        "evidence": evidence,
    }


def _http_request_bytes(
    method: str, url: str, headers: Mapping[str, str], body: bytes | None
) -> bytes:
    if method not in {"GET", "PUT"}:
        raise ProbeError(f"presigned method {method!r} is unsupported by the probe")
    request = Request(url, data=body, method=method, headers=dict(headers))
    with urlopen(request, timeout=15) as response:  # noqa: S310 - URL is provider-generated.
        value = response.read()
    if not isinstance(value, bytes):
        raise ProbeError("presigned request returned a non-byte response")
    return value


def _validate_identifier(value: str, name: str) -> None:
    if _SAFE_IDENTIFIER.fullmatch(value) is None:
        raise ValueError(f"{name} must be a safe non-empty identifier")


def _validate_prefix(value: str) -> None:
    if not value or value.startswith("/") or ".." in value or "//" in value:
        raise ValueError("key_prefix must be a relative, non-empty path")
    if any(
        not segment or not re.fullmatch(r"[A-Za-z0-9_.:-]+", segment)
        for segment in value.split("/")
    ):
        raise ValueError("key_prefix contains an unsafe segment")


def _required_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty")
    return value.strip()


def _safe_detail(exc: Exception) -> str:
    text = str(exc).replace("\r", " ").replace("\n", " ")
    text = re.sub(r"https?://[^\s]+", "<provider-url>", text)
    text = re.sub(
        r"(?i)(?:access[_-]?key|secret|token|signature)[^\s=]*=[^\s]+", "<redacted>", text
    )
    return text[:240] or exc.__class__.__name__


def _build_store(
    endpoint: str, region: str, access_key: str, secret_key: str, bucket: str
) -> ManagedObjectStore:
    client = create_boto3_client(
        endpoint_url=endpoint,
        region=region,
        access_key_id=access_key,
        secret_access_key=secret_key,
        addressing_style="path",
    )
    # The probe uses a generated, cleanup-bounded prefix.  A non-versioned
    # temporary policy avoids deleting unrelated object versions during cleanup.
    policy = BucketPolicy(bucket, versioned=False, ttl_seconds=None, audit_deletions=False)
    return S3ObjectStore(client, policies={bucket: policy})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default=os.environ.get("AUDIO_PLATFORM_S3_ENDPOINT_URL"))
    parser.add_argument("--region", default=os.environ.get("AUDIO_PLATFORM_S3_REGION", "us-east-1"))
    parser.add_argument("--bucket", default=os.environ.get("AUDIO_PLATFORM_S3_ASSET_BUCKET"))
    parser.add_argument(
        "--observed-by",
        default=os.environ.get("AUDIO_PLATFORM_PROBE_OBSERVED_BY", "infrastructure-operator"),
    )
    parser.add_argument(
        "--server-version", default=os.environ.get("AUDIO_PLATFORM_S3_SERVER_VERSION", "unknown")
    )
    parser.add_argument(
        "--configuration-fingerprint",
        default=os.environ.get("AUDIO_PLATFORM_S3_CONFIGURATION_FINGERPRINT", "unknown"),
    )
    parser.add_argument("--key-prefix")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/evidence/internal-app/seaweedfs-capabilities.json"),
    )
    args = parser.parse_args()
    endpoint = args.endpoint
    bucket = args.bucket
    access_key = os.environ.get("AUDIO_PLATFORM_S3_ACCESS_KEY_ID")
    secret_key = os.environ.get("AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY")
    if not all(
        isinstance(value, str) and value for value in (endpoint, bucket, access_key, secret_key)
    ):
        parser.error(
            "endpoint, bucket, and AUDIO_PLATFORM_S3_ACCESS_KEY_ID/SECRET_ACCESS_KEY are required"
        )
    assert isinstance(endpoint, str)
    assert isinstance(bucket, str)
    assert isinstance(access_key, str)
    assert isinstance(secret_key, str)
    store = _build_store(endpoint, args.region, access_key, secret_key, bucket)
    report = run_probe(
        store,
        bucket=bucket,
        observed_by=args.observed_by,
        endpoint_url=endpoint,
        server_version=args.server_version,
        configuration_fingerprint=args.configuration_fingerprint,
        key_prefix=args.key_prefix,
        request_bytes=_http_request_bytes,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    statuses = {
        name: cast(Mapping[str, Any], report["capabilities"][name])["status"]
        for name in CAPABILITIES
    }
    print(
        f"SeaweedFS capability probe wrote {args.output}; "
        + ", ".join(f"{key}={value}" for key, value in statuses.items())
    )
    return (
        0
        if all(value == "passed" for value in statuses.values())
        and report["cleanup"]["status"] == "passed"
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
