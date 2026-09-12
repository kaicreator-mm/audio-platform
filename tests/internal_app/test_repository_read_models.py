from __future__ import annotations

import pytest
from burmese_music.persistence import InMemoryLibraryRepository, SqlAlchemyLibraryRepository


@pytest.mark.parametrize(
    "repository_factory",
    [InMemoryLibraryRepository, lambda: SqlAlchemyLibraryRepository("sqlite://")],
)
def test_operation_and_activity_read_models_are_consistent(repository_factory, tmp_path):
    repository = repository_factory()
    repository.create_schema()
    repository.seed_operator()
    song = repository.create_song("Read model fixture", "operator_local")
    asset_path = tmp_path / "fixture.mp3"
    asset_path.write_bytes(b"fixture")
    asset = repository.create_asset(
        asset_id="asset_fixture",
        kind="audio.source",
        object_uri=asset_path.as_uri(),
        content_hash="a" * 64,
        size_bytes=asset_path.stat().st_size,
        media_type="audio/mpeg",
        source_path=str(asset_path),
        metadata={},
        operator_id="operator_local",
    )
    version = repository.create_version(
        song_id=song["id"],
        asset_id=asset["id"],
        role="audio.source",
        operator_id="operator_local",
    )
    operation = repository.create_operation(
        operation_type="audio.transform.test",
        output_version_id=version["id"],
        input_version_ids_by_role={"source": version["id"]},
        parameters={"sample_rate_hz": 48000},
    )

    operations, cursor = repository.list_operations(
        limit=10, song_id=song["id"], operation_type="audio.transform.test"
    )
    assert cursor is None
    assert operations == [operation]
    assert operations[0]["input_version_ids_by_role"] == {"source": version["id"]}
    assert operations[0]["parameters"] == {"sample_rate_hz": 48000}
    assert repository.list_version_edges(song["id"]) == [
        {
            "operation_id": operation["id"],
            "role": "source",
            "input_version_id": version["id"],
            "output_version_id": version["id"],
        }
    ]
    assert repository.version_node(version)["input_operation_id"] == operation["id"]

    activities, activity_cursor = repository.list_activities(limit=10, song_id=song["id"])
    assert activity_cursor is None
    assert len(activities) == 1
    assert activities[0]["id"] == repository.get_activity(activities[0]["id"])["id"]
    assert activities[0]["kind"] == "version.created"
    assert activities[0]["details"] == {"version_id": version["id"]}


@pytest.mark.parametrize("repository_factory", [lambda: SqlAlchemyLibraryRepository("sqlite://")])
def test_sql_eval_read_model_decodes_result(repository_factory):
    repository = repository_factory()
    repository.create_schema()
    repository.seed_operator()
    run = repository.create_eval_run(
        spec_id="phase1",
        spec_hash="b" * 64,
        candidate="local",
        dataset_hash="c" * 64,
        operator_id="operator_local",
    )
    page, cursor = repository.list_eval_runs(limit=10)
    assert cursor is None
    assert page[0]["id"] == run["id"]
    assert page[0]["result"] is None
    assert "result_json" not in page[0]
    assert repository.get_eval_run(run["id"])["result"] is None


def test_version_list_read_is_bounded_not_n_plus_one(tmp_path):
    """The bulk version read model issues a bounded set of queries regardless
    of the number of versions (previously one follow-up tree per version)."""
    import sqlalchemy as sa

    database_url = f"sqlite:///{tmp_path / 'readmodel.db'}"
    repository = SqlAlchemyLibraryRepository(database_url)
    repository.create_schema()
    repository.seed_operator()
    song = repository.create_song("Bulk read", "operator_local")
    asset_path = tmp_path / "bulk.mp3"
    asset_path.write_bytes(b"bulk-fixture")
    asset = repository.create_asset(
        asset_id="asset_bulk",
        kind="audio.source",
        object_uri=asset_path.as_uri(),
        content_hash="b" * 64,
        size_bytes=asset_path.stat().st_size,
        media_type="audio/mpeg",
        source_path=str(asset_path),
        metadata={},
        operator_id="operator_local",
    )
    for index in range(6):
        repository.create_version(
            song_id=song["id"],
            asset_id=asset["id"],
            role="audio.source",
            operator_id="operator_local",
            version_id=f"version_bulk_{index}",
        )

    engine = repository.engine
    queries: list[str] = []

    def _after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        queries.append(str(statement))

    sa.event.listen(engine, "after_cursor_execute", _after_cursor_execute)
    try:
        versions = repository.list_versions(song["id"])
    finally:
        sa.event.remove(engine, "after_cursor_execute", _after_cursor_execute)

    assert len(versions) == 6
    assert {version["id"] for version in versions} == {
        f"version_bulk_{index}" for index in range(6)
    }
    # Bulk builder: versions + lifecycle + links/assets, plus the engine's
    # implicit connection bookkeeping; never one query per version.
    assert len(queries) <= 5, f"expected a bounded read, got {len(queries)} queries"
