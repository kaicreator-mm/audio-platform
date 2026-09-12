from __future__ import annotations

from datetime import UTC, datetime

import pytest
from adapters.storage import (
    INGESTION,
    PRIMARY,
    FilesystemObjectStore,
    InvalidObjectKey,
    ObjectConflict,
    ObjectNotFound,
    ObjectStoreError,
)


def _clock(value: datetime):
    return lambda: value


def test_filesystem_store_confines_keys_and_round_trips_bytes(tmp_path):
    store = FilesystemObjectStore(tmp_path)
    uri = store.put(PRIMARY.name, "versions/v1/audio.wav", b"audio")

    assert uri == "filesystem://primary/versions/v1/audio.wav"
    assert store.get(PRIMARY.name, "versions/v1/audio.wav") == b"audio"
    with pytest.raises(InvalidObjectKey):
        store.put(PRIMARY.name, "../outside", b"no")
    with pytest.raises(ObjectNotFound):
        store.get(PRIMARY.name, "missing.wav")


def test_versioned_key_is_idempotent_but_rejects_different_bytes(tmp_path):
    store = FilesystemObjectStore(tmp_path)
    first = store.put(PRIMARY.name, "artifact.json", b"one")

    assert store.put(PRIMARY.name, "artifact.json", b"one") == first
    with pytest.raises(ObjectConflict):
        store.put(PRIMARY.name, "artifact.json", b"two")


def test_filesystem_byte_put_enforces_object_size_limit(tmp_path, monkeypatch):
    import adapters.storage.filesystem as filesystem

    monkeypatch.setattr(filesystem, "MAX_OBJECT_SIZE", 3)
    store = FilesystemObjectStore(tmp_path)

    with pytest.raises(ValueError, match="2 GiB"):
        store.put(PRIMARY.name, "too-large.bin", b"four")


def test_filesystem_get_detects_bytes_changed_outside_the_store(tmp_path):
    store = FilesystemObjectStore(tmp_path)
    store.put(PRIMARY.name, "artifact.json", b"one")
    (tmp_path / PRIMARY.name / "artifact.json").write_bytes(b"tampered")

    with pytest.raises(ObjectStoreError, match="integrity check"):
        store.get(PRIMARY.name, "artifact.json")


def test_filesystem_delete_validates_metadata_before_removing_bytes(tmp_path):
    store = FilesystemObjectStore(tmp_path)
    store.put(PRIMARY.name, "artifact.json", b"one")
    metadata_path = tmp_path / PRIMARY.name / "artifact.json.meta.json"
    metadata_path.write_text(
        '{"bucket":"primary","key":"artifact.json","object_hash":"bad"}',
        encoding="utf-8",
    )

    with pytest.raises(ObjectStoreError, match="metadata"):
        store.hard_delete(PRIMARY.name, "artifact.json")
    assert (tmp_path / PRIMARY.name / "artifact.json").is_file()


def test_ingestion_expiry_hard_deletes_and_audits(tmp_path):
    start = datetime(2026, 8, 27, 0, 0, tzinfo=UTC)
    store = FilesystemObjectStore(tmp_path, clock=_clock(start))
    store.put(INGESTION.name, "upload.wav", b"reference")

    audits = store.sweep_expired(start.replace(hour=1))
    assert len(audits) == 1
    assert audits[0].bucket == INGESTION.name
    assert audits[0].reason == "hard_delete"
    with pytest.raises(ObjectNotFound):
        store.get(INGESTION.name, "upload.wav")
    assert store.deletion_audit() == audits
