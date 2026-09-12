from __future__ import annotations

import pytest
from burmese_music.application import ApplicationConflict, LibraryService
from burmese_music.persistence import SqlAlchemyLibraryRepository


def _repository() -> SqlAlchemyLibraryRepository:
    repository = SqlAlchemyLibraryRepository("sqlite://")
    repository.create_schema()
    repository.seed_operator()
    return repository


def test_sqlalchemy_unit_of_work_rolls_back_all_core_writes(tmp_path) -> None:
    repository = _repository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
    )

    def operation(command: LibraryService) -> None:
        command.repository.create_song("will roll back", "operator_local", song_id="song_tx")
        raise RuntimeError("forced failure")

    with pytest.raises(RuntimeError, match="forced failure"):
        service.execute_with_audit(
            operation,
            operator_id="operator_local",
            action="test.transaction",
            resource_type="song",
            resource_id="song_tx",
        )

    assert repository.get_song("song_tx") is None
    assert repository.list_operators(limit=10)[0]


def test_complete_analysis_rolls_back_graph_when_artifact_write_fails(
    tmp_path, monkeypatch
) -> None:
    repository = _repository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
    )
    song = repository.create_song("source", "operator_local", song_id="song_source")
    asset = repository.create_asset(
        asset_id="asset_source",
        kind="audio.source",
        object_uri="filesystem://primary/source.wav",
        content_hash="a" * 64,
        size_bytes=1,
        media_type="audio/wav",
        operator_id="operator_local",
    )
    version = repository.create_version(
        song_id=song["id"],
        asset_id=asset["id"],
        role="audio.source",
        operator_id="operator_local",
        version_id="version_source",
    )
    job = repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": version["id"]},
        requested_by="operator_local",
        idempotency_key="analysis-tx",
        correlation_id="corr-tx",
        max_attempts=1,
    )
    repository.transition_job(job["id"], expected_state="created", next_state="queued", patch={})
    repository.claim_job(job["id"])

    original = repository.create_analysis_artifact

    def fail_after_write(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("forced artifact failure")

    monkeypatch.setattr(repository, "create_analysis_artifact", fail_after_write)
    with pytest.raises(ApplicationConflict, match="result could not be linked atomically"):
        service.complete_analysis(
            job["id"],
            output_assets=[{"asset_id": asset["id"], "role": "analysis.output"}],
            artifacts=[{"result": {"observed": True}}],
        )

    assert repository.get_job(job["id"])["state"] == "running"
    assert repository.get_version_for_asset(song["id"], asset["id"])["id"] == version["id"]
    assert repository.list_operations(limit=10)[0] == []
