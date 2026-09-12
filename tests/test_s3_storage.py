from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from adapters.storage import (
    INGESTION,
    PRIMARY,
    BucketPolicy,
    ObjectConflict,
    ObjectNotFound,
    ObjectStoreError,
    S3ObjectStore,
)


class Missing(KeyError):
    pass


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}
        self.deletes: list[dict[str, Any]] = []

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = {
            "Body": kwargs["Body"],
            "Metadata": dict(kwargs["Metadata"]),
        }
        return {}

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        try:
            return self.objects[(kwargs["Bucket"], kwargs["Key"])]
        except KeyError as exc:
            raise Missing() from exc

    def head_object(self, **kwargs: Any) -> dict[str, Any]:
        try:
            return self.objects[(kwargs["Bucket"], kwargs["Key"])]
        except KeyError as exc:
            raise Missing() from exc

    def delete_object(self, **kwargs: Any) -> dict[str, Any]:
        self.deletes.append(kwargs)
        self.objects.pop((kwargs["Bucket"], kwargs["Key"]), None)
        return {}

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        bucket = kwargs["Bucket"]
        return {
            "Contents": [{"Key": key} for b, key in self.objects if b == bucket],
            "IsTruncated": False,
        }

    def list_object_versions(self, **kwargs: Any) -> dict[str, Any]:
        return {"Versions": [], "DeleteMarkers": []}


class PaginatedVersionFake(FakeS3):
    def __init__(self) -> None:
        super().__init__()
        self.version_requests: list[dict[str, Any]] = []

    def list_object_versions(self, **kwargs: Any) -> dict[str, Any]:
        self.version_requests.append(kwargs)
        if len(self.version_requests) == 1:
            return {
                "Versions": [{"Key": kwargs["Prefix"], "VersionId": "v1"}],
                "DeleteMarkers": [],
                "IsTruncated": True,
                "NextKeyMarker": kwargs["Prefix"],
                "NextVersionIdMarker": "v1",
            }
        return {
            "Versions": [],
            "DeleteMarkers": [{"Key": kwargs["Prefix"], "VersionId": "v2"}],
            "IsTruncated": False,
        }


def _clock(value: datetime):
    return lambda: value


def test_s3_store_round_trips_and_rejects_versioned_drift():
    client = FakeS3()
    store = S3ObjectStore(client)

    assert store.put(PRIMARY.name, "artifacts/a.json", b"one") == ("s3://primary/artifacts/a.json")
    assert store.get(PRIMARY.name, "artifacts/a.json") == b"one"
    assert store.put(PRIMARY.name, "artifacts/a.json", b"one").startswith("s3://")
    with pytest.raises(ObjectConflict):
        store.put(PRIMARY.name, "artifacts/a.json", b"two")


def test_s3_byte_put_enforces_object_size_limit(monkeypatch):
    import adapters.storage.s3 as s3_storage

    monkeypatch.setattr(s3_storage, "MAX_OBJECT_SIZE", 3)
    store = S3ObjectStore(FakeS3())

    with pytest.raises(ValueError, match="2 GiB"):
        store.put(PRIMARY.name, "too-large.bin", b"four")


def test_s3_get_detects_bytes_changed_outside_the_store():
    client = FakeS3()
    store = S3ObjectStore(client)
    store.put(PRIMARY.name, "artifact.json", b"one")
    client.objects[(PRIMARY.name, "artifact.json")]["Body"] = b"tampered"

    with pytest.raises(ObjectStoreError, match="integrity check"):
        store.get(PRIMARY.name, "artifact.json")


def test_s3_hard_delete_removes_all_paginated_versions():
    client = PaginatedVersionFake()
    store = S3ObjectStore(client)
    store.put(PRIMARY.name, "artifact.json", b"one")
    store.hard_delete(PRIMARY.name, "artifact.json")

    assert len(client.version_requests) == 2
    assert client.version_requests[1]["KeyMarker"] == "artifact.json"
    assert client.version_requests[1]["VersionIdMarker"] == "v1"
    assert {entry["VersionId"] for entry in client.deletes} == {"v1", "v2"}


def test_s3_ingestion_sweep_records_audit_and_deletes():
    start = datetime(2026, 8, 27, 0, 0, tzinfo=UTC)
    client = FakeS3()
    recorded = []
    store = S3ObjectStore(
        client,
        clock=_clock(start),
        audit_sink=recorded.append,
        not_found=lambda exc: isinstance(exc, Missing),
    )
    store.put(INGESTION.name, "upload.wav", b"reference")

    audits = store.sweep_expired(start.replace(hour=1))
    assert len(audits) == 1
    assert audits[0].reason == "hard_delete"
    assert recorded == list(audits)
    with pytest.raises(ObjectNotFound):
        store.get(INGESTION.name, "upload.wav")


def test_s3_file_upload_preserves_ingestion_ttl_metadata(tmp_path):
    start = datetime(2026, 8, 27, 0, 0, tzinfo=UTC)
    client = FakeS3()
    store = S3ObjectStore(
        client,
        clock=_clock(start),
        not_found=lambda exc: isinstance(exc, Missing),
    )
    source = tmp_path / "upload.wav"
    source.write_bytes(b"reference")

    store.put_file(INGESTION.name, "upload.wav", source, media_type="audio/wav")

    metadata = client.objects[(INGESTION.name, "upload.wav")]["Metadata"]
    assert metadata["created-at"] == start.isoformat()
    assert metadata["expires-at"] == start.replace(hour=1).isoformat()


def test_s3_custom_policy_can_be_used_for_a_non_versioned_bucket():
    client = FakeS3()
    policy = BucketPolicy("test", versioned=False, ttl_seconds=None, audit_deletions=False)
    store = S3ObjectStore(client, policies={policy.name: policy})

    store.put(policy.name, "key", b"one")
    store.put(policy.name, "key", b"two")
    assert store.get(policy.name, "key") == b"two"
    store.hard_delete(policy.name, "key")
    assert store.deletion_audit() == ()
