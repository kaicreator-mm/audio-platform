from __future__ import annotations

import hashlib
import wave

from burmese_music.application import LibraryService
from burmese_music.persistence import InMemoryLibraryRepository


def _wav(path):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(44100)
        output.writeframes(b"\x00\x00" * 4410)


def test_canonicalization_creates_48khz_content_addressed_output(tmp_path):
    source_root = tmp_path / "music"
    source_root.mkdir()
    source = source_root / "demo.wav"
    _wav(source)
    repository = InMemoryLibraryRepository()
    repository.seed_operator()
    service = LibraryService(repository, data_dir=tmp_path / "data", source_root=source_root)

    imported = service.import_source_file(source, operator_id="operator_local")
    job = service.request_canonicalization(
        song_id=imported["song"]["id"],
        input_version_id=imported["version"]["id"],
        operator_id="operator_local",
        idempotency_key="canonicalize-1",
        correlation_id="corr-1",
    )

    result = service.run_canonicalization(job["id"])
    assert result["state"] == "succeeded"
    output_version_id = result["result"]["output_version_id"]
    output = service.get_version(output_version_id)
    assert output["id"] != imported["version"]["id"]
    output_asset = output["asset_links"][0]["asset"]
    assert output_asset["sample_rate_hz"] == 48_000
    object_key = f"assets/sha256/{output_asset['content_hash'][:2]}/{output_asset['content_hash']}"
    assert (
        output_asset["content_hash"]
        == hashlib.sha256(service.object_store.get("primary", object_key)).hexdigest()
    )
    assert output_asset["object_uri"].startswith("filesystem://primary/assets/sha256/")
    operations = service.page_operations(limit=10, song_id=imported["song"]["id"])
    assert operations.items[0]["type"] == "audio.canonicalize"
    assert operations.items[0]["output_version_id"] == output_version_id


def test_source_import_uses_streaming_object_store_upload(tmp_path, monkeypatch):
    source_root = tmp_path / "music"
    source_root.mkdir()
    source = source_root / "streamed.wav"
    _wav(source)
    repository = InMemoryLibraryRepository()
    repository.seed_operator()
    service = LibraryService(repository, data_dir=tmp_path / "data", source_root=source_root)

    original_put_file = service.object_store.put_file
    calls = []

    def record_put_file(bucket, key, path, *, media_type):
        calls.append((bucket, key, path, media_type))
        return original_put_file(bucket, key, path, media_type=media_type)

    def unexpected_put(*args, **kwargs):
        raise AssertionError("source import should not materialize the whole file")

    monkeypatch.setattr(service.object_store, "put_file", record_put_file)
    monkeypatch.setattr(service.object_store, "put", unexpected_put)

    imported = service.import_source_file(source, operator_id="operator_local")

    assert imported["asset"]["id"].startswith("asset_")
    assert len(calls) == 1
    bucket, key, uploaded_path, media_type = calls[0]
    assert bucket == "primary"
    assert key.startswith("assets/sha256/")
    assert uploaded_path == source
    assert media_type == "audio/wav"


def test_waveform_is_cached_as_an_immutable_artifact(tmp_path, monkeypatch):
    source_root = tmp_path / "music"
    source_root.mkdir()
    source = source_root / "demo.wav"
    _wav(source)
    repository = InMemoryLibraryRepository()
    repository.seed_operator()
    service = LibraryService(repository, data_dir=tmp_path / "data", source_root=source_root)
    imported = service.import_source_file(source, operator_id="operator_local")

    first = service.waveform(imported["asset"]["id"], max_points=64)

    def unexpected_decode(*args, **kwargs):
        raise AssertionError("waveform decoder should not run for a cached profile")

    monkeypatch.setattr("burmese_music.application.library.subprocess.run", unexpected_decode)
    second = service.waveform(imported["asset"]["id"], max_points=64)
    assert second == first
