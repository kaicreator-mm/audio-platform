"""Upload state-machine CAS regression tests for v1.1 P0-04.

Upload transitions must be enforced by one conditional UPDATE at the database
boundary with a ``rowcount == 1`` requirement; zero-row outcomes raise a stable
``state_conflict`` instead of silently reporting success.  These tests run the
same scenarios against the SQL store (real DB CAS, file-backed SQLite) and the
in-memory store (same semantics) to prove exactly one concurrent transition
wins.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

import pytest
from burmese_music.persistence import InMemoryLibraryRepository, SqlAlchemyLibraryRepository


@pytest.fixture(params=["sql", "memory"])
def repository(request, tmp_path):
    if request.param == "sql":
        repo = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'uploads.db'}")
        repo.create_schema()
    else:
        repo = InMemoryLibraryRepository()
    yield repo
    if request.param == "sql":
        repo._engine.dispose()


def _create_session(repository, *, upload_id: str = "upload_race", state: str = "created"):
    repository.create_upload_session(
        upload_id=upload_id,
        operator_id="operator_local",
        song_id="song_upload",
        filename="race.wav",
        media_type="audio/wav",
        size_bytes=10,
        content_hash="a" * 64,
        multipart=False,
        bucket="reference-ingestion",
        object_key="uploads/race.wav",
        object_uri="s3://reference-ingestion/uploads/race.wav",
        path="runtime/uploads/race.part",
        token_hash="t" * 64,
        expires_at=(datetime.now(UTC) + timedelta(minutes=15)).isoformat(),
    )
    if state != "created":
        repository.mark_upload_complete(upload_id, [])
    return repository.get_upload_session(upload_id)


def _run_race(repository, upload_id: str, operations):
    """Run each (label, callable) concurrently; return the per-thread outcome."""
    barrier = threading.Barrier(len(operations))
    outcomes: dict[str, object] = {}
    errors: list[BaseException] = []

    def runner(label: str, fn):
        try:
            barrier.wait()
            fn()
            outcomes[label] = "won"
        except RuntimeError as exc:
            outcomes[label] = str(exc)
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    threads = [
        threading.Thread(target=runner, args=(label, fn), name=label) for label, fn in operations
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads), "a race thread did not finish"
    assert not errors, errors
    return outcomes


def test_complete_vs_expire_race_exactly_one_wins(repository) -> None:
    session = _create_session(repository)
    upload_id = session["id"]
    outcomes = _run_race(
        repository,
        upload_id,
        [
            ("complete", lambda: repository.mark_upload_complete(upload_id, [])),
            ("expire", lambda: repository.mark_upload_expired(upload_id)),
        ],
    )
    winners = [label for label, value in outcomes.items() if value == "won"]
    assert len(winners) == 1, outcomes
    assert all(
        value == "state_conflict" for label, value in outcomes.items() if label not in winners
    ), outcomes
    final = repository.get_upload_session(upload_id)
    assert final["state"] == ("completed" if winners[0] == "complete" else "expired")
    assert final["revision"] == 1


def test_duplicate_completion_is_rejected(repository) -> None:
    session = _create_session(repository)
    upload_id = session["id"]
    repository.mark_upload_complete(upload_id, [])
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.mark_upload_complete(upload_id, [])
    assert repository.get_upload_session(upload_id)["state"] == "completed"


def test_import_vs_expire_on_completed_session(repository) -> None:
    session = _create_session(repository, state="completed")
    upload_id = session["id"]
    repository.mark_upload_imported(upload_id, "asset_imported")
    assert repository.get_upload_session(upload_id)["state"] == "imported"
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.mark_upload_expired(upload_id)


def test_expire_vs_import_on_writable_session(repository) -> None:
    session = _create_session(repository)
    upload_id = session["id"]
    repository.mark_upload_expired(upload_id)
    assert repository.get_upload_session(upload_id)["state"] == "expired"
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.mark_upload_imported(upload_id, "asset_late")
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.mark_upload_complete(upload_id, [])


def test_import_requires_completed_state(repository) -> None:
    session = _create_session(repository)
    upload_id = session["id"]
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.mark_upload_imported(upload_id, "asset_early")


def test_record_part_is_state_cas(repository) -> None:
    session = _create_session(repository)
    upload_id = session["id"]
    part = {"part_number": 1, "etag": "etag-1", "size_bytes": 5}
    updated = repository.record_upload_part(upload_id, part)
    assert updated["state"] == "uploading"
    assert updated["revision"] == 1
    repository.mark_upload_complete(upload_id, [part])
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.record_upload_part(
            upload_id, {"part_number": 2, "etag": "etag-2", "size_bytes": 5}
        )
