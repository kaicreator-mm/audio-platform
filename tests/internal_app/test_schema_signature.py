"""P1-06: canonical schema signature detects drift.

A table name or an Alembic revision is not enough: the drift gate compares
columns, nullability, PKs, uniques, CHECKs (and FKs on PostgreSQL) against the
canonical contract derived from the acknowledged repository metadata plus the
accepted migration constraint suites.  These tests prove a deliberately
tampered fixture is reported even though every table name still exists.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from burmese_music.persistence import SqlAlchemyLibraryRepository
from sqlalchemy import create_engine, text

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_internal_app_schema.py"
spec = importlib.util.spec_from_file_location("check_internal_app_schema", SCRIPT)
assert spec is not None and spec.loader is not None
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


@pytest.fixture
def repository(tmp_path):
    repo = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'signature.db'}")
    repo.create_schema()
    repo.seed_operator()
    yield repo
    repo._engine.dispose()


def _findings(repository) -> list[str]:
    return checker.compare(
        checker.canonical_contract(),
        checker.reflect_schema(repository.engine),
        ignore_fks=True,
    )


def test_complete_schema_has_no_drift(repository) -> None:
    assert _findings(repository) == []


def test_contract_covers_every_app_owned_table() -> None:
    contract = checker.canonical_contract()
    for table in checker.COVERED_TABLES:
        assert table in contract, f"contract is missing {table}"
    jobs = contract["jobs"]
    assert "id" in jobs["columns"]
    assert jobs["columns"]["state"]["nullable"] is False
    assert "ck_jobs_state" in jobs["checks"]
    assert "ix_jobs_dispatchable" in jobs["indexes"]


def test_missing_column_is_reported_even_though_table_exists(repository) -> None:
    with repository.engine.begin() as conn:
        conn.execute(text("ALTER TABLE songs DROP COLUMN content_hash"))
    findings = _findings(repository)
    assert any("songs" in f and "content_hash is missing" in f for f in findings)


def test_missing_index_is_reported(repository) -> None:
    with repository.engine.begin() as conn:
        conn.execute(text("DROP INDEX ix_jobs_created"))
    findings = _findings(repository)
    assert any("jobs" in f and "ix_jobs_created" in f and "missing indexes" in f for f in findings)


def test_table_name_with_wrong_shape_is_not_accepted(tmp_path) -> None:
    """A table that exists by name but with a partial schema is a drift."""
    engine = create_engine(f"sqlite:///{tmp_path / 'partial.db'}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE jobs (id TEXT PRIMARY KEY NOT NULL)"))
    observed = checker.reflect_schema(engine)
    engine.dispose()
    canonical = checker.canonical_contract()
    findings = checker.compare(canonical, observed, ignore_fks=True)
    report = "\n".join(findings)
    assert "jobs: column" in report
    assert any("missing" in finding for finding in findings), report


def test_result_is_secret_free(repository) -> None:
    findings = _findings(repository)
    joined = "\n".join(findings)
    # No connection strings, credentials or values in drift output.
    for secret_marker in ("://", "password", "secret", "token", "Bearer"):
        assert secret_marker not in joined
