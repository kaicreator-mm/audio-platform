from __future__ import annotations

import hashlib
from pathlib import Path

from adapters.generation.base import (
    GeneratedAsset,
    GenerationCandidate,
    GenerationResult,
)
from adapters.generation.minimax import MiniMaxMusicProvider
from burmese_music.application import LibraryService
from burmese_music.persistence import InMemoryLibraryRepository
from media_core import ExecutionProvenance


def test_generation_worker_persists_provider_asset_version_and_operation(
    tmp_path: Path, monkeypatch
) -> None:
    repository = InMemoryLibraryRepository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
        human_gates_enabled=True,
    )
    song = service.create_song("Generated fixture", "operator_local")
    audio = b"generated-audio"
    output = tmp_path / "provider.mp3"
    output.write_bytes(audio)

    class FakeProvider:
        def generate(self, _request):
            return GenerationResult(
                candidates=(
                    GenerationCandidate(
                        index=0,
                        assets=(
                            GeneratedAsset(
                                uri=output.resolve().as_uri(),
                                content_hash=hashlib.sha256(audio).hexdigest(),
                                role="audio.master",
                                sample_rate=44_100,
                                duration_samples=44_100,
                            ),
                        ),
                    ),
                ),
                provenance=ExecutionProvenance(
                    provider="minimax",
                    provider_model="minimax-music-3.0",
                    request_id="request-1",
                    timestamp="2026-01-01T00:00:00+00:00",
                    output_hash=hashlib.sha256(b"candidate").hexdigest(),
                    prompt="fixture",
                ),
            )

    monkeypatch.setattr(MiniMaxMusicProvider, "from_env", classmethod(lambda cls: FakeProvider()))
    job = repository.create_job(
        kind="voice.generate",
        queue="generation",
        payload={
            "song_id": song["id"],
            "use_case": "internal",
            "provider_id": "minimax",
            "model_id": "minimax-music-3.0",
            "parameters": {"prompt": "fixture"},
        },
        requested_by="operator_local",
        idempotency_key="generation-1",
        correlation_id="correlation-1",
        max_attempts=1,
    )

    completed = service.run_generation(job["id"])

    assert completed["state"] == "succeeded"
    assert completed["result"]["request_id"] == "request-1"
    assert completed["result"]["candidates"][0]["version_id"]
    assert repository.list_operations(limit=10)[0][0]["type"] == "audio.generation"
