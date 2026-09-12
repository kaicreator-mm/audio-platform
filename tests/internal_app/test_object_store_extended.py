from __future__ import annotations

from typing import Any

import pytest
from adapters.storage import (
    PRIMARY,
    ByteRange,
    FilesystemObjectStore,
    ObjectNotFound,
    ObjectStoreError,
    S3ObjectStore,
)


def test_filesystem_store_supports_metadata_range_copy_and_multipart(tmp_path):
    store = FilesystemObjectStore(tmp_path)
    uri = store.put(PRIMARY.name, "assets/source.bin", b"abcdef")

    head = store.head(PRIMARY.name, "assets/source.bin")
    assert head.uri == uri
    assert head.content_hash
    assert head.size_bytes == 6
    assert store.exists(PRIMARY.name, "assets/source.bin")
    assert store.get_range(PRIMARY.name, "assets/source.bin", ByteRange(1, 4)) == b"bcd"

    copied = store.copy(
        PRIMARY.name,
        "assets/source.bin",
        PRIMARY.name,
        "assets/copy.bin",
        head.content_hash,
    )
    assert copied.uri.endswith("assets/copy.bin")
    assert store.get(PRIMARY.name, "assets/copy.bin") == b"abcdef"

    data = b"a" * (32 * 1024 * 1024)
    digest = __import__("hashlib").sha256(data).hexdigest()
    upload = store.create_multipart(
        PRIMARY.name, "assets/multipart.bin", digest, len(data), "audio/wav"
    )
    first = store.upload_part(upload.multipart_upload_id, 1, data[: 16 * 1024 * 1024])
    # A restarted API process must recover both the upload metadata and the
    # already persisted part bytes before completing the provider-neutral flow.
    restarted = FilesystemObjectStore(tmp_path)
    restarted.restore_multipart(
        upload.multipart_upload_id,
        bucket=PRIMARY.name,
        key="assets/multipart.bin",
        content_hash=digest,
        size_bytes=len(data),
        media_type="audio/wav",
        expires_at=upload.expires_at,
    )
    second = restarted.upload_part(upload.multipart_upload_id, 2, data[16 * 1024 * 1024 :])
    assert first.part_number == 1
    assert second.part_number == 2
    completed = restarted.complete_multipart(upload.multipart_upload_id, [second, first])
    assert completed.uri.endswith("assets/multipart.bin")
    assert restarted.get(PRIMARY.name, "assets/multipart.bin") == data


def test_filesystem_store_rejects_invalid_ranges_and_presigns_closed(tmp_path):
    store = FilesystemObjectStore(tmp_path)
    store.put(PRIMARY.name, "asset.bin", b"abc")
    with pytest.raises(ObjectStoreError):
        store.get_range(PRIMARY.name, "asset.bin", ByteRange(0, 4))
    with pytest.raises(ObjectStoreError, match="presign"):
        store.presign_get(PRIMARY.name, "asset.bin")


def test_filesystem_copy_does_not_materialize_source_bytes(tmp_path, monkeypatch):
    store = FilesystemObjectStore(tmp_path)
    store.put(PRIMARY.name, "assets/source.bin", b"abcdef")

    def unexpected_get(*args, **kwargs):
        raise AssertionError("filesystem copy should stream from the source path")

    monkeypatch.setattr(store, "get", unexpected_get)
    copied = store.copy(
        PRIMARY.name,
        "assets/source.bin",
        PRIMARY.name,
        "assets/copy.bin",
        store.head(PRIMARY.name, "assets/source.bin").content_hash,
    )

    assert copied.size_bytes == 6


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}
        self.multipart: dict[str, dict[str, Any]] = {}
        self.next_upload = 0

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = {
            "Body": kwargs["Body"],
            "Metadata": dict(kwargs["Metadata"]),
            "ContentLength": len(kwargs["Body"]),
            "ContentType": kwargs.get("ContentType"),
        }
        return {}

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        value = self.objects[(kwargs["Bucket"], kwargs["Key"])]
        body = value["Body"]
        if "Range" in kwargs:
            start, end = kwargs["Range"].removeprefix("bytes=").split("-")
            start_i, end_i = int(start), int(end)
            body = body[start_i : end_i + 1]
            return {
                **value,
                "Body": body,
                "ContentRange": f"bytes {start_i}-{end_i}/{len(value['Body'])}",
            }
        return value

    def head_object(self, **kwargs: Any) -> dict[str, Any]:
        return self.objects[(kwargs["Bucket"], kwargs["Key"])]

    def delete_object(self, **kwargs: Any) -> dict[str, Any]:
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

    def copy_object(self, **kwargs: Any) -> dict[str, Any]:
        source_bucket, source_key = kwargs["CopySource"]["Bucket"], kwargs["CopySource"]["Key"]
        value = self.objects[(source_bucket, source_key)]
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = dict(value)
        return {}

    def generate_presigned_url(self, **kwargs: Any) -> str:
        return f"https://s3.test/{kwargs['Params']['Bucket']}/{kwargs['Params']['Key']}?op={kwargs['ClientMethod']}"

    def create_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        self.next_upload += 1
        upload_id = f"upload-{self.next_upload}"
        self.multipart[upload_id] = {**kwargs, "parts": {}}
        return {"UploadId": upload_id}

    def upload_part(self, **kwargs: Any) -> dict[str, Any]:
        self.multipart[kwargs["UploadId"]]["parts"][kwargs["PartNumber"]] = kwargs["Body"]
        return {"ETag": f"etag-{kwargs['PartNumber']}"}

    def complete_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        state = self.multipart.pop(kwargs["UploadId"])
        body = b"".join(
            state["parts"][part["PartNumber"]] for part in kwargs["MultipartUpload"]["Parts"]
        )
        metadata = dict(state.get("Metadata", {}))
        metadata["sha256"] = __import__("hashlib").sha256(body).hexdigest()
        self.put_object(
            Bucket=state["Bucket"],
            Key=state["Key"],
            Body=body,
            Metadata=metadata,
        )
        return {}

    def abort_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        self.multipart.pop(kwargs["UploadId"], None)
        return {}


def test_s3_store_exposes_extended_lifecycle_methods():
    client = FakeS3()
    store = S3ObjectStore(client)
    store.put(PRIMARY.name, "assets/source.bin", b"abcdef")
    assert store.head(PRIMARY.name, "assets/source.bin").size_bytes == 6
    assert store.get_range(PRIMARY.name, "assets/source.bin", ByteRange(1, 4)) == b"bcd"
    assert store.presign_get(PRIMARY.name, "assets/source.bin").url.startswith("https://s3.test/")
    assert store.presign_put(
        PRIMARY.name,
        "assets/next.bin",
        "a" * 64,
        1,
        "audio/wav",
    ).url.startswith("https://s3.test/")
    copied = store.copy(
        PRIMARY.name,
        "assets/source.bin",
        PRIMARY.name,
        "assets/copy.bin",
        store.head(PRIMARY.name, "assets/source.bin").content_hash,
    )
    assert copied.uri.endswith("assets/copy.bin")

    data = b"a" * (32 * 1024 * 1024)
    digest = __import__("hashlib").sha256(data).hexdigest()
    upload = store.create_multipart(
        PRIMARY.name, "assets/multipart.bin", digest, len(data), "audio/wav"
    )
    first = store.upload_part(upload.multipart_upload_id, 1, data[: 16 * 1024 * 1024])
    second = store.upload_part(upload.multipart_upload_id, 2, data[16 * 1024 * 1024 :])
    assert store.complete_multipart(upload.multipart_upload_id, [first, second]).uri.endswith(
        "assets/multipart.bin"
    )

    abort = store.create_multipart(
        PRIMARY.name, "assets/aborted.bin", digest, len(data), "audio/wav"
    )
    store.abort_multipart(abort.multipart_upload_id)
    with pytest.raises(ObjectNotFound):
        store.abort_multipart(abort.multipart_upload_id)
