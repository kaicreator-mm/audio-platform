from __future__ import annotations

from pathlib import Path

import pytest
from burmese_music.application import ApplicationConflict, CapabilityUnavailable, LibraryService
from burmese_music.persistence import InMemoryLibraryRepository


def _service(tmp_path: Path) -> tuple[LibraryService, str]:
    repository = InMemoryLibraryRepository()
    service = LibraryService(repository, data_dir=tmp_path / "data", source_root=tmp_path / "music")
    song = service.create_song("Order fixture", "operator_local")
    asset = service.repository.create_asset(
        asset_id="asset-order-fixture",
        kind="audio.source",
        object_uri="file:///order-fixture.wav",
        content_hash="0" * 64,
        size_bytes=1,
        media_type="audio/wav",
        operator_id="operator_local",
    )
    version = service.repository.create_version(
        song_id=song["id"],
        asset_id=asset["id"],
        role="audio.source",
        operator_id="operator_local",
    )
    return service, str(version["id"])


def test_human_performance_order_is_idempotent_and_transitions(tmp_path: Path) -> None:
    service, version_id = _service(tmp_path)
    assignment = {"source": "human", "role": "lead", "start_sample": 0, "end_sample": 48000}
    created = service.create_performance_order(
        operator_id="operator_local",
        version_id=version_id,
        assignments=[assignment],
        idempotency_key="order-1",
    )
    replay = service.create_performance_order(
        operator_id="operator_local",
        version_id=version_id,
        assignments=[assignment],
        idempotency_key="order-1",
    )
    assert replay["id"] == created["id"]
    assert created["state"] == "not_requested"
    queued = service.transition_performance_order(
        created["id"], "preparing", expected_revision=created["revision"]
    )
    assert queued["revision"] == 1
    with pytest.raises(ApplicationConflict, match="cannot be changed"):
        service.transition_performance_order(created["id"], "accepted", expected_revision=1)


def test_synthetic_assignment_is_not_promoted_by_order_creation(tmp_path: Path) -> None:
    service, version_id = _service(tmp_path)
    with pytest.raises(CapabilityUnavailable, match="explicit human"):
        service.create_performance_order(
            operator_id="operator_local",
            version_id=version_id,
            assignments=[{"source": "clone", "role": "lead"}],
            idempotency_key="clone-1",
        )
