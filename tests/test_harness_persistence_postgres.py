"""P0-03: PostgreSQL evidence for the Harness registry (opt-in, real PG).

Fast SQLite mechanics cannot stand in for the authoritative PostgreSQL
evidence. This module runs only when ``AUDIO_PLATFORM_P003_TEST_DATABASE_URL``
is explicitly provided (e.g. the shared dev instance's dedicated throwaway
database):

    AUDIO_PLATFORM_P003_TEST_DATABASE_URL=postgresql+psycopg://... \
        uv run pytest tests/test_harness_persistence_postgres.py -q

Without the variable the module skips, so a missing PostgreSQL can never
masquerade as a passed PostgreSQL gate.

Covered evidence: migrations to head on PostgreSQL, the version-immutability
trigger (any identity-column UPDATE rejected at the database level), the
write-once snapshot trigger, the append-only alias audit trigger (0020), the
composite FK that makes cross-package aliases structurally impossible, CHECK
vocabulary enforcement, alias CAS under two real connections, and
content-hash uniqueness.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError

ROOT = Path(__file__).resolve().parents[1]
TEST_URL = os.environ.get("AUDIO_PLATFORM_P003_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    TEST_URL is None,
    reason="AUDIO_PLATFORM_P003_TEST_DATABASE_URL not set; PostgreSQL gate not configured",
)

STAMP = "2026-09-11T12:00:00+00:00"


@pytest.fixture(scope="module")
def database_url() -> str:
    assert TEST_URL is not None
    env = dict(os.environ)
    env["AUDIO_PLATFORM_DATABASE_URL"] = str(TEST_URL)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return str(TEST_URL)


@pytest.fixture
def conn(database_url: str):
    engine = sa.create_engine(database_url)
    with engine.begin() as connection:
        yield connection
    engine.dispose()


def _seed_release(conn: Any, package_id: str) -> str:
    version_id = f"{package_id}@0.1.0"
    conn.execute(
        sa.text(
            "INSERT INTO harness_packages (package_id, display_name, description, "
            "depends_on_json, created_at, updated_at) "
            "VALUES (:pid, 'Package', 'd', '[]', :ts, :ts) ON CONFLICT DO NOTHING"
        ),
        {"pid": package_id, "ts": STAMP},
    )
    conn.execute(
        sa.text(
            "INSERT INTO harness_versions (version_id, package_id, version, status, "
            "execution_mode, risk_level, primitive_ids_json, created_at, created_by) "
            "VALUES (:vid, :pid, '0.1.0', 'proposed', 'assisted', 'low', :primitives, "
            ":ts, 'author') ON CONFLICT DO NOTHING"
        ),
        {
            "vid": version_id,
            "pid": package_id,
            "ts": STAMP,
            "primitives": '["p.one"]',
        },
    )
    return version_id


def _expect_db_error(conn: Any, statement: str, params: dict[str, Any], match: str) -> None:
    """Assert a statement fails, keeping the outer transaction usable.

    A failed statement aborts the enclosing PostgreSQL transaction, so every
    expected-error assertion runs inside its own SAVEPOINT which is rolled
    back afterwards.
    """

    nested = conn.begin_nested()
    try:
        with pytest.raises(DBAPIError, match=match):
            conn.execute(sa.text(statement), params)
    finally:
        nested.rollback()


def test_versions_identity_is_immutable_at_the_database_level(conn: Any) -> None:
    package_id = f"pg.guard.{uuid.uuid4().hex[:8]}"
    version_id = _seed_release(conn, package_id)
    # Raw identity UPDATEs must be rejected by the 0019 trigger.
    _expect_db_error(
        conn,
        "UPDATE harness_versions SET primitive_ids_json = '[]' WHERE version_id = :v",
        {"v": version_id},
        match="immutable",
    )
    _expect_db_error(
        conn,
        "UPDATE harness_versions SET created_by = 'attacker' WHERE version_id = :v",
        {"v": version_id},
        match="immutable",
    )
    # Only the sanctioned status/updated_at CAS path may move a version.
    conn.execute(
        sa.text(
            "UPDATE harness_versions SET status = 'reviewed', updated_at = :ts "
            "WHERE version_id = :v"
        ),
        {"ts": STAMP, "v": version_id},
    )
    status = conn.execute(
        sa.text("SELECT status FROM harness_versions WHERE version_id = :v"),
        {"v": version_id},
    ).scalar_one()
    assert status == "reviewed"


def test_snapshots_are_write_once_at_the_database_level(conn: Any) -> None:
    package_id = f"pg.snap.{uuid.uuid4().hex[:8]}"
    version_id = _seed_release(conn, package_id)
    conn.execute(
        sa.text(
            "INSERT INTO harness_snapshots (snapshot_id, package_id, version_id, "
            "compiler_version, compiled_at, content_hash, payload_json) "
            "VALUES ('hsnap-' || :sfx, :pid, :vid, 'c', :ts, :h, '{}')"
        ),
        {
            "sfx": uuid.uuid4().hex[:12],
            "pid": package_id,
            "vid": version_id,
            "ts": STAMP,
            "h": "a" * 64,
        },
    )
    snapshot_id = conn.execute(
        sa.text("SELECT snapshot_id FROM harness_snapshots WHERE package_id = :pid"),
        {"pid": package_id},
    ).scalar_one()
    with pytest.raises(DBAPIError, match="write-once"):
        conn.execute(
            sa.text("UPDATE harness_snapshots SET payload_json = '{}' WHERE snapshot_id = :s"),
            {"s": snapshot_id},
        )


def test_alias_audit_log_is_append_only_at_the_database_level(conn: Any) -> None:
    package_id = f"pg.audit.{uuid.uuid4().hex[:8]}"
    version_id = _seed_release(conn, package_id)
    conn.execute(
        sa.text(
            "INSERT INTO harness_alias_audit_log (package_id, alias, from_version_id, "
            "to_version_id, revision, updated_at, updated_by) "
            "VALUES (:pid, 'active', NULL, :vid, 1, :ts, 'release-manager')"
        ),
        {"pid": package_id, "vid": version_id, "ts": STAMP},
    )
    entry_id = conn.execute(
        sa.text("SELECT id FROM harness_alias_audit_log WHERE package_id = :pid"),
        {"pid": package_id},
    ).scalar_one()
    # Migration 0020 rejects both UPDATE and DELETE on the audit log.
    _expect_db_error(
        conn,
        "UPDATE harness_alias_audit_log SET updated_by = 'attacker' WHERE id = :id",
        {"id": entry_id},
        match="append-only",
    )
    _expect_db_error(
        conn,
        "DELETE FROM harness_alias_audit_log WHERE id = :id",
        {"id": entry_id},
        match="append-only",
    )


def test_composite_fk_and_check_constraints_enforced(conn: Any) -> None:
    attacker_package = f"pg.fk.a.{uuid.uuid4().hex[:8]}"
    victim_package = f"pg.fk.b.{uuid.uuid4().hex[:8]}"
    victim_version = _seed_release(conn, victim_package)
    _seed_release(conn, attacker_package)
    insert_alias = (
        "INSERT INTO harness_aliases (package_id, alias, version_id, revision, "
        "updated_at, updated_by) VALUES (:pid, :alias, :vid, 1, :ts, 'attacker')"
    )
    # alias rows may not point at another package's version
    _expect_db_error(
        conn,
        insert_alias,
        {"pid": attacker_package, "alias": "active", "vid": victim_version, "ts": STAMP},
        match="violates foreign key constraint",
    )
    # alias vocabulary is CHECK-enforced
    _expect_db_error(
        conn,
        insert_alias,
        {
            "pid": attacker_package,
            "alias": "latest",
            "vid": f"{attacker_package}@0.1.0",
            "ts": STAMP,
        },
        match="violates check constraint",
    )


def test_alias_cas_across_two_connections(database_url: str) -> None:
    engine = sa.create_engine(database_url)
    try:
        with engine.begin() as setup:
            package_id = f"pg.cas.{uuid.uuid4().hex[:8]}"
            version_id = _seed_release(setup, package_id)
        conn_a = engine.connect()
        try:
            # Reader A observes revision 0; a second writer then creates the alias.
            assert (
                conn_a.execute(
                    sa.text(
                        "SELECT revision FROM harness_aliases "
                        "WHERE package_id = :pid AND alias = 'active'"
                    ),
                    {"pid": package_id},
                ).scalar()
                is None
            )
            with engine.begin() as writer:
                writer.execute(
                    sa.text(
                        "INSERT INTO harness_aliases (package_id, alias, version_id, "
                        "revision, updated_at, updated_by) "
                        "VALUES (:pid, 'active', :vid, 1, :ts, 'writer-b')"
                    ),
                    {"pid": package_id, "vid": version_id, "ts": STAMP},
                )
            # A's CAS on the now-stale revision 0 must lose (read committed).
            with engine.begin() as loser:
                result = loser.execute(
                    sa.text(
                        "UPDATE harness_aliases SET version_id = :vid, revision = 1 "
                        "WHERE package_id = :pid AND alias = 'active' AND revision = 0"
                    ),
                    {"vid": version_id, "pid": package_id},
                )
                assert result.rowcount == 0, "stale CAS must not move the alias"
            current = conn_a.execute(
                sa.text(
                    "SELECT revision, version_id FROM harness_aliases "
                    "WHERE package_id = :pid AND alias = 'active'"
                ),
                {"pid": package_id},
            ).one()
            assert current.revision == 1 and current.version_id == version_id
        finally:
            conn_a.close()
    finally:
        engine.dispose()


def test_content_hash_is_unique_per_snapshot(conn: Any) -> None:
    package_id = f"pg.hash.{uuid.uuid4().hex[:8]}"
    version_id = _seed_release(conn, package_id)
    suffix = uuid.uuid4().hex[:12]
    conn.execute(
        sa.text(
            "INSERT INTO harness_snapshots (snapshot_id, package_id, version_id, "
            "compiler_version, compiled_at, content_hash, payload_json) "
            "VALUES (:sid, :pid, :vid, 'c', :ts, :h, '{}')"
        ),
        {
            "sid": f"hsnap-{suffix}",
            "pid": package_id,
            "vid": version_id,
            "ts": STAMP,
            "h": "c" * 64,
        },
    )
    with pytest.raises(IntegrityError):
        conn.execute(
            sa.text(
                "INSERT INTO harness_snapshots (snapshot_id, package_id, version_id, "
                "compiler_version, compiled_at, content_hash, payload_json) "
                "VALUES (:sid, :pid, :vid, 'c', :ts, :h, '{}')"
            ),
            {
                "sid": f"hsnap-{uuid.uuid4().hex[:12]}",
                "pid": package_id,
                "vid": version_id,
                "ts": STAMP,
                "h": "c" * 64,
            },
        )
