"""P0-05: platform upload session id and provider multipart id must never be swapped.

The provider/S3 multipart upload ID is a different identity from the platform
``upload_sessions.id``.  This test drives a multipart upload with intentionally
different values for both and asserts the provider SDK calls always address the
provider multipart upload ID while durable platform transitions always address
the platform upload session id.  It fails if the two are swapped.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from adapters.storage import FilesystemObjectStore, MultipartPart
from burmese_music.application import LibraryService
from burmese_music.persistence import InMemoryLibraryRepository

PART_BYTES = 16 * 1024 * 1024


class _RecordingMultipartStore:
    """Wrap a real store and record the provider multipart IDs it was given."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.provider_part_ids: list[str] = []
        self.provider_complete_ids: list[str] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def upload_part(self, multipart_upload_id: str, part_number: int, data: bytes) -> MultipartPart:
        self.provider_part_ids.append(multipart_upload_id)
        return self.inner.upload_part(multipart_upload_id, part_number, data)

    def complete_multipart(
        self, multipart_upload_id: str, parts: tuple[MultipartPart, ...] | list[MultipartPart]
    ) -> Any:
        self.provider_complete_ids.append(multipart_upload_id)
        return self.inner.complete_multipart(multipart_upload_id, parts)

    def restore_multipart(self, multipart_upload_id: str, **kwargs: Any) -> None:
        self.inner.restore_multipart(multipart_upload_id, **kwargs)


def _service(
    tmp_path: Path,
) -> tuple[LibraryService, _RecordingMultipartStore, InMemoryLibraryRepository]:
    repository = InMemoryLibraryRepository()
    repository.seed_operator()
    store = _RecordingMultipartStore(FilesystemObjectStore(tmp_path / "objects"))
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
        human_gates_enabled=True,
        object_store=store,
    )
    return service, store, repository


def _multipart_session(service: LibraryService) -> tuple[str, str, str]:
    song = service.create_song("Multipart ids", "operator_local")
    payload = b"x" * (2 * PART_BYTES)
    session = service.create_upload_session(
        song_id=song["id"],
        filename="big.wav",
        media_type="audio/wav",
        size_bytes=len(payload),
        content_hash=hashlib.sha256(payload).hexdigest(),
        multipart=True,
        operator_id="operator_local",
        correlation_id="p05-session",
    )
    upload_id = session["upload_id"]
    token = session["requests"][0]["headers"]["X-Upload-Token"]
    return upload_id, token, payload


def test_provider_and_platform_ids_are_never_swapped(tmp_path: Path) -> None:
    service, store, repository = _service(tmp_path)
    upload_id, token, payload = _multipart_session(service)

    provider_id = repository.get_upload_session(upload_id)["multipart_upload_id"]
    # The two identities are intentionally different.
    assert isinstance(provider_id, str) and provider_id
    assert provider_id != upload_id

    # Upload both parts.
    first = service.write_upload_part(
        upload_id,
        1,
        payload[:PART_BYTES],
        token,
        operator_id="operator_local",
        correlation_id="p05-part-1",
    )
    second = service.write_upload_part(
        upload_id,
        2,
        payload[PART_BYTES:],
        token,
        operator_id="operator_local",
        correlation_id="p05-part-2",
    )

    # Provider calls addressed the provider multipart upload id.
    assert store.provider_part_ids == [provider_id, provider_id]
    assert upload_id not in store.provider_part_ids

    # Durable part records live under the platform upload session id.
    recorded = repository.get_upload_session(upload_id)
    assert recorded["state"] == "uploading"
    assert [part["part_number"] for part in recorded["completed_parts"]] == [1, 2]

    # Import completes the provider upload and transitions the platform row.
    result = service.import_upload(
        upload_id=upload_id,
        completed_parts=[first, second],
        operator_id="operator_local",
        correlation_id="p05-import",
    )
    assert store.provider_complete_ids == [provider_id]
    assert upload_id not in store.provider_complete_ids
    final = repository.get_upload_session(upload_id)
    assert final["state"] == "imported"
    assert result["asset"]["content_hash"] == hashlib.sha256(payload).hexdigest()


def test_audit_uses_platform_session_id_not_provider_id(tmp_path: Path) -> None:
    service, _store, repository = _service(tmp_path)
    upload_id, token, payload = _multipart_session(service)
    service.write_upload_part(
        upload_id,
        1,
        payload[:PART_BYTES],
        token,
        operator_id="operator_local",
        correlation_id="p05-audit",
    )
    provider_id = repository.get_upload_session(upload_id)["multipart_upload_id"]
    events = [dict(event) for event in repository.audit_events]
    joined = repr(events)
    # Audit resources/logs address the platform upload session id; the provider
    # multipart upload id must never be persisted as a resource identifier.
    assert upload_id in joined
    assert provider_id not in joined
    upload_events = [event for event in events if event["resource_type"] == "upload_session"]
    assert upload_events and all(event["resource_id"] == upload_id for event in upload_events)
