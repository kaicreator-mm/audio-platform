from __future__ import annotations

from pathlib import Path

import pytest
from burmese_music.application import CapabilityUnavailable, LibraryService
from burmese_music.persistence import InMemoryLibraryRepository


def test_performer_task_creation_is_gated_but_listing_is_available(tmp_path: Path) -> None:
    repository = InMemoryLibraryRepository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
        human_gates_enabled=False,
    )
    song = service.create_song("Performer fixture", "operator_local")
    with pytest.raises(CapabilityUnavailable, match="rights gate"):
        service.create_performer_task(
            operator_id="operator_local",
            song_id=song["id"],
            performer_ref="performer-1",
            rights_evidence_ref="evidence/ref",
            idempotency_key="task-1",
        )
    assert service.page_performer_tasks(limit=10).as_dict() == {
        "items": [],
        "next_cursor": None,
    }

    enabled = LibraryService(
        repository,
        data_dir=tmp_path / "enabled-data",
        source_root=tmp_path / "music",
        human_gates_enabled=True,
    )
    created = enabled.create_performer_task(
        operator_id="operator_local",
        song_id=song["id"],
        performer_ref="performer-1",
        rights_evidence_ref="evidence/ref",
        idempotency_key="task-1",
    )
    assert created["state"] == "authorized"
    page = enabled.page_performer_tasks(limit=10, performer_id="performer-1")
    assert [item["id"] for item in page.items] == [created["id"]]
