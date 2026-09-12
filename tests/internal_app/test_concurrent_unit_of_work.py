"""Regression gate: concurrent unit-of-work transaction isolation.

The v1.1 P0-01 defect temporarily replaced the shared repository's
``engine`` with a transaction facade while a unit of work was open.  A second
concurrent request could then observe or overwrite the first request's
facade, so writes crossed connections and rollback in one unit of work could
undo or leak into another.

This test drives two real unit-of-work boundaries in separate threads against
a file-backed SQLite engine (a fresh connection is allocated per UoW) and
proves rollback of one cannot affect the other's committed row.
"""

from __future__ import annotations

import threading
from typing import Any

import pytest
from burmese_music.persistence import SqlAlchemyLibraryRepository
from burmese_music.persistence.unit_of_work import NestedUnitOfWorkError


@pytest.fixture
def file_repository(tmp_path):
    repository = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'concurrent.db'}")
    repository.create_schema()
    repository.seed_operator()
    yield repository
    repository._engine.dispose()


def test_concurrent_uows_isolate_connections_and_rollback(file_repository) -> None:
    repository = file_repository
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_rolled_back = threading.Event()
    results: dict[str, Any] = {}
    errors: list[BaseException] = []

    def thread_a() -> None:
        try:
            with repository.unit_of_work() as uow:
                a_entered.set()
                assert b_entered.wait(timeout=15)
                # Written through the shared repository *after* UoW B is open;
                # with the old shared-engine design this would land on B's
                # connection and survive A's rollback.
                uow.songs.add({"id": "song_a", "title": "from A", "created_by": "operator_local"})
                uow.rollback()
            a_rolled_back.set()
            results["a"] = repository.get_song("song_a")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    def thread_b() -> None:
        try:
            assert a_entered.wait(timeout=15)
            with repository.unit_of_work() as uow:
                b_entered.set()
                assert a_rolled_back.wait(timeout=15)
                uow.songs.add({"id": "song_b", "title": "from B", "created_by": "operator_local"})
                uow.commit()
            results["b"] = repository.get_song("song_b")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a, name="uow-a")
    b = threading.Thread(target=thread_b, name="uow-b")
    a.start()
    b.start()
    a.join(timeout=30)
    b.join(timeout=30)
    assert not a.is_alive(), "thread A did not finish"
    assert not b.is_alive(), "thread B did not finish"

    assert not errors, errors
    # A's write was rolled back and must not leak through B's commit.
    assert results["a"] is None
    # B's committed write survives A's concurrent rollback.
    assert results["b"] is not None
    assert results["b"]["id"] == "song_b"


def test_concurrent_uow_commit_survives_sibling_rollback(file_repository) -> None:
    repository = file_repository
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_committed = threading.Event()
    results: dict[str, Any] = {}
    errors: list[BaseException] = []

    def thread_a() -> None:
        try:
            with repository.unit_of_work() as uow:
                a_entered.set()
                assert b_entered.wait(timeout=15)
                uow.songs.add(
                    {"id": "song_c", "title": "committed", "created_by": "operator_local"}
                )
                uow.commit()
            a_committed.set()
            results["a"] = repository.get_song("song_c")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    def thread_b() -> None:
        try:
            assert a_entered.wait(timeout=15)
            with repository.unit_of_work() as uow:
                b_entered.set()
                assert a_committed.wait(timeout=15)
                uow.songs.add(
                    {"id": "song_d", "title": "rolled back", "created_by": "operator_local"}
                )
                uow.rollback()
            results["b"] = repository.get_song("song_d")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a, name="uow-c")
    b = threading.Thread(target=thread_b, name="uow-d")
    a.start()
    b.start()
    a.join(timeout=30)
    b.join(timeout=30)
    assert not a.is_alive(), "thread A did not finish"
    assert not b.is_alive(), "thread B did not finish"

    assert not errors, errors
    # A's commit is not undone by B's later rollback.
    assert results["a"] is not None
    assert results["a"]["id"] == "song_c"
    # B's own write is rolled back.
    assert results["b"] is None


def test_two_concurrent_commits_affect_only_their_own_writes(file_repository) -> None:
    repository = file_repository
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_committed = threading.Event()
    results: dict[str, Any] = {}
    errors: list[BaseException] = []

    def thread_a() -> None:
        try:
            with repository.unit_of_work() as uow:
                a_entered.set()
                assert b_entered.wait(timeout=15)
                uow.songs.add({"id": "song_e", "title": "from A", "created_by": "operator_local"})
                uow.commit()
            a_committed.set()
            results["a"] = repository.get_song("song_e")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    def thread_b() -> None:
        try:
            assert a_entered.wait(timeout=15)
            with repository.unit_of_work() as uow:
                b_entered.set()
                assert a_committed.wait(timeout=15)
                uow.songs.add({"id": "song_f", "title": "from B", "created_by": "operator_local"})
                uow.commit()
            results["b"] = repository.get_song("song_f")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a, name="uow-e")
    b = threading.Thread(target=thread_b, name="uow-f")
    a.start()
    b.start()
    a.join(timeout=30)
    b.join(timeout=30)
    assert not a.is_alive(), "thread A did not finish"
    assert not b.is_alive(), "thread B did not finish"

    assert not errors, errors
    assert results["a"] is not None and results["a"]["id"] == "song_e"
    assert results["b"] is not None and results["b"]["id"] == "song_f"


def test_concurrent_exception_rolls_back_only_failing_uow(file_repository) -> None:
    repository = file_repository
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_finished = threading.Event()
    results: dict[str, Any] = {}
    errors: list[BaseException] = []

    def thread_a() -> None:
        try:
            try:
                with repository.unit_of_work() as uow:
                    a_entered.set()
                    assert b_entered.wait(timeout=15)
                    uow.songs.add(
                        {"id": "song_g", "title": "fails", "created_by": "operator_local"}
                    )
                    raise RuntimeError("forced failure in A")
            except RuntimeError as exc:
                errors.append(exc)
            results["a"] = repository.get_song("song_g")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)
        finally:
            a_finished.set()

    def thread_b() -> None:
        try:
            assert a_entered.wait(timeout=15)
            with repository.unit_of_work() as uow:
                b_entered.set()
                assert a_finished.wait(timeout=15)
                uow.songs.add(
                    {"id": "song_h", "title": "committed", "created_by": "operator_local"}
                )
                uow.commit()
            results["b"] = repository.get_song("song_h")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a, name="uow-g")
    b = threading.Thread(target=thread_b, name="uow-h")
    a.start()
    b.start()
    a.join(timeout=30)
    b.join(timeout=30)
    assert not a.is_alive(), "thread A did not finish"
    assert not b.is_alive(), "thread B did not finish"

    # A raised: its __exit__ rolled back only A's transaction.
    assert any(isinstance(exc, RuntimeError) for exc in errors)
    assert results["a"] is None
    # B's committed write is untouched by A's exception rollback.
    assert results["b"] is not None and results["b"]["id"] == "song_h"


def test_same_context_nested_uow_is_rejected_deterministically(file_repository) -> None:
    repository = file_repository
    with repository.unit_of_work() as uow:
        with pytest.raises(NestedUnitOfWorkError):
            with repository.unit_of_work() as nested:  # noqa: F841
                pass
        uow.songs.add({"id": "song_i", "title": "outer", "created_by": "operator_local"})
        uow.commit()
    # After the rejected nesting the outer boundary still commits and a fresh
    # boundary can be entered in the same context.
    assert repository.get_song("song_i") is not None
    with repository.unit_of_work() as after:
        after.songs.add({"id": "song_j", "title": "after", "created_by": "operator_local"})
        after.commit()
    assert repository.get_song("song_j") is not None


def test_shared_store_never_exposes_another_contexts_transaction(file_repository) -> None:
    repository = file_repository
    real_engine = repository._engine
    assert repository.engine is real_engine

    a_entered = threading.Event()
    main_checked = threading.Event()
    observed: dict[str, object] = {}
    errors: list[BaseException] = []

    def thread_a() -> None:
        try:
            with repository.unit_of_work() as uow:
                a_entered.set()
                # Inside A's context the store resolves to A's bound facade.
                observed["inside_a"] = repository.engine
                assert main_checked.wait(timeout=15)
                uow.rollback()
            observed["after_a"] = repository.engine
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a, name="uow-facade")
    a.start()
    assert a_entered.wait(timeout=15)
    # The main thread/context must not observe A's transaction facade.
    assert repository.engine is real_engine
    main_checked.set()
    a.join(timeout=30)
    assert not a.is_alive(), "thread A did not finish"
    assert not errors, errors

    assert observed["inside_a"] is not real_engine
    # After the unit of work closes, the shared store exposes the real engine.
    assert observed["after_a"] is real_engine
