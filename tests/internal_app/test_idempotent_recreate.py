"""F-LOCAL-04-1 regression: the idempotent re-create contract stays dialect-neutral.

``SqlAlchemyLibraryRepository.create_performer_task`` /
``create_performance_order`` / ``create_qc_result`` implement idempotent
re-create by catching the failed INSERT and re-SELECTing the existing row.
That fallback must behave identically on every supported dialect:

* an exact re-create returns the existing row,
* a re-create with different content raises ``RuntimeError("content_conflict")``,
* a first create is untouched and returns the new row.

This module pins that contract on the SQLite profile (where a failed INSERT
only aborts the statement).  The PostgreSQL counterpart — the failed INSERT
aborts the whole transaction there, which is what F-LOCAL-04-1 got wrong —
lives in ``tests/internal_app/test_postgresql_integration.py``.
"""

from __future__ import annotations

from typing import Any

import pytest
from burmese_music.persistence import SqlAlchemyLibraryRepository

TEST_ASSIGNMENTS: list[dict[str, Any]] = [{"part": "part1", "performer_ref": "performer-idem"}]
TEST_CHECKS: dict[str, Any] = {"loudness_ok": True}


@pytest.fixture
def repository() -> Any:
    repo = SqlAlchemyLibraryRepository("sqlite://")
    repo.create_schema()
    yield repo
    repo.engine.dispose()


def _song_with_version(repository: Any) -> tuple[str, str]:
    repository.seed_operator()
    song = repository.create_song("Idempotency fixture", "operator_local")
    asset = repository.create_asset(
        asset_id=f"asset_{song['id']}",
        kind="audio.source",
        object_uri="file:///idempotency-fixture.wav",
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
    return str(song["id"]), str(version["id"])


def test_performer_task_recreate_returns_existing_row(repository: Any) -> None:
    song_id, _ = _song_with_version(repository)
    created = repository.create_performer_task(
        id="performer-task-idem",
        song_id=song_id,
        performer_ref="performer-idem",
        rights_evidence_ref="evidence/idem",
    )
    recreated = repository.create_performer_task(
        id="performer-task-idem",
        song_id=song_id,
        performer_ref="performer-idem",
        rights_evidence_ref="evidence/idem",
    )
    # The existing row is returned (not a second insert); created_at differs
    # in representation between the pre-insert dict and the DB-decoded row.
    assert recreated["id"] == created["id"]
    assert recreated["song_id"] == created["song_id"]
    assert recreated["performer_ref"] == created["performer_ref"]
    assert recreated["rights_evidence_ref"] == created["rights_evidence_ref"]


def test_performer_task_recreate_conflict_is_content_conflict(repository: Any) -> None:
    song_id, _ = _song_with_version(repository)
    repository.create_performer_task(
        id="performer-task-idem",
        song_id=song_id,
        performer_ref="performer-idem",
        rights_evidence_ref="evidence/idem",
    )
    with pytest.raises(RuntimeError, match="content_conflict"):
        repository.create_performer_task(
            id="performer-task-idem",
            song_id=song_id,
            performer_ref="performer-other",
            rights_evidence_ref="evidence/idem",
        )


def test_performance_order_recreate_returns_existing_row(repository: Any) -> None:
    _, version_id = _song_with_version(repository)
    created = repository.create_performance_order(
        id="performance-order-idem",
        version_id=version_id,
        performer_task_id=None,
        created_by="operator_local",
        assignments=TEST_ASSIGNMENTS,
    )
    recreated = repository.create_performance_order(
        id="performance-order-idem",
        version_id=version_id,
        performer_task_id=None,
        created_by="operator_local",
        assignments=TEST_ASSIGNMENTS,
    )
    assert recreated["id"] == created["id"]
    assert recreated["version_id"] == created["version_id"]
    assert recreated["assignments"] == TEST_ASSIGNMENTS


def test_performance_order_recreate_conflict_is_content_conflict(repository: Any) -> None:
    _, version_id = _song_with_version(repository)
    repository.create_performance_order(
        id="performance-order-idem",
        version_id=version_id,
        performer_task_id=None,
        created_by="operator_local",
        assignments=TEST_ASSIGNMENTS,
    )
    with pytest.raises(RuntimeError, match="content_conflict"):
        repository.create_performance_order(
            id="performance-order-idem",
            version_id=version_id,
            performer_task_id=None,
            created_by="operator_local",
            assignments=[{"part": "part2", "performer_ref": "performer-other"}],
        )


def test_qc_result_recreate_returns_existing_row(repository: Any) -> None:
    _, version_id = _song_with_version(repository)
    created = repository.create_qc_result(
        id="qc-result-idem",
        version_id=version_id,
        checks=TEST_CHECKS,
        submitted_by="operator_local",
    )
    recreated = repository.create_qc_result(
        id="qc-result-idem",
        version_id=version_id,
        checks=TEST_CHECKS,
        submitted_by="operator_local",
    )
    assert recreated["id"] == created["id"]
    assert recreated["version_id"] == created["version_id"]
    assert recreated["checks"] == TEST_CHECKS
    assert recreated["submitted_by"] == created["submitted_by"]


def test_qc_result_recreate_conflict_is_content_conflict(repository: Any) -> None:
    _, version_id = _song_with_version(repository)
    repository.create_qc_result(
        id="qc-result-idem",
        version_id=version_id,
        checks=TEST_CHECKS,
        submitted_by="operator_local",
    )
    with pytest.raises(RuntimeError, match="content_conflict"):
        repository.create_qc_result(
            id="qc-result-idem",
            version_id=version_id,
            checks={"loudness_ok": False},
            submitted_by="operator_local",
        )


def test_song_recreate_stays_idempotent(repository: Any) -> None:
    """Control: the fresh-connection fallback create_song already uses."""
    repository.seed_operator()
    created = repository.create_song("Song idem", "operator_local", song_id="song-idem")
    recreated = repository.create_song("Song idem", "operator_local", song_id="song-idem")
    assert recreated["id"] == created["id"]
