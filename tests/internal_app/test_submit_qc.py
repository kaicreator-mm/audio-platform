from __future__ import annotations

from pathlib import Path

import pytest
from burmese_music.application import ApplicationConflict, LibraryService
from burmese_music.persistence import InMemoryLibraryRepository


def _service(tmp_path: Path) -> tuple[LibraryService, InMemoryLibraryRepository, str]:
    repository = InMemoryLibraryRepository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
        human_gates_enabled=True,
    )
    song = service.create_song("QC fixture", "operator_local")
    asset = repository.create_asset(
        asset_id="asset_qc",
        kind="audio.source",
        object_uri="memory://asset_qc",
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
    )
    return service, repository, str(version["id"])


def test_submit_qc_is_idempotent_and_paginated(tmp_path: Path) -> None:
    service, _repository, version_id = _service(tmp_path)
    checks = {"clipping": "pass", "loudness": {"observed": -14.2}}
    first = service.submit_qc(
        operator_id="operator_local",
        version_id=version_id,
        checks=checks,
        idempotency_key="qc-1",
    )
    replay = service.submit_qc(
        operator_id="operator_local",
        version_id=version_id,
        checks=checks,
        idempotency_key="qc-1",
    )
    assert replay["id"] == first["id"]
    assert service.page_qc_results(version_id=version_id, limit=10).items[0]["checks"] == checks
    with pytest.raises(ApplicationConflict, match="different QC content"):
        service.submit_qc(
            operator_id="operator_local",
            version_id=version_id,
            checks={"clipping": "fail"},
            idempotency_key="qc-1",
        )
