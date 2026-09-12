"""P0-03/P0-09: migrations 0019+0020 create (and downgrade) the Harness schema.

The repo's Alembic chain is SQLite-runnable (the local developer profile),
so the migration is exercised here deterministically without credentials;
the PostgreSQL-specific immutability triggers (version identity guard,
write-once snapshots and the append-only alias audit log) are covered by the
env-gated ``tests/test_harness_persistence_postgres.py``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import sqlalchemy as sa

ROOT = Path(__file__).resolve().parents[1]

HARNESS_TABLES = (
    "harness_packages",
    "harness_versions",
    "harness_aliases",
    "harness_snapshots",
    "harness_alias_audit_log",
)


def _run_alembic(database_url: str, *command: str) -> None:
    env = dict(os.environ)
    env["AUDIO_PLATFORM_DATABASE_URL"] = database_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *command],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def _inspect(database_url: str) -> Any:
    engine = sa.create_engine(database_url)
    try:
        return sa.inspect(engine)
    finally:
        engine.dispose()


def test_migration_upgrade_creates_harness_registry(tmp_path: Path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migrate_upgrade.db').as_posix()}"
    _run_alembic(database_url, "upgrade", "head")
    inspector = _inspect(database_url)
    tables = set(inspector.get_table_names())
    for table in HARNESS_TABLES:
        assert table in tables, f"migration must create {table}"

    version_columns = {col["name"] for col in inspector.get_columns("harness_versions")}
    assert {
        "version_id",
        "package_id",
        "version",
        "status",
        "execution_mode",
        "risk_level",
        "primitive_ids_json",
        "created_at",
        "created_by",
        "updated_at",
    } <= version_columns

    alias_fk = [
        fk
        for fk in inspector.get_foreign_keys("harness_aliases")
        if fk.get("name") == "fk_harness_aliases_version"
    ]
    assert alias_fk, "aliases must reference versions through the composite FK"
    assert tuple(alias_fk[0]["constrained_columns"]) == ("package_id", "version_id")

    snapshot_checks = {
        check["name"] for check in inspector.get_check_constraints("harness_snapshots")
    }
    assert "ck_harness_snapshots_hash_len" in snapshot_checks
    version_unique = {
        constraint["name"] for constraint in inspector.get_unique_constraints("harness_versions")
    }
    assert "uq_harness_versions_package_version_id" in version_unique
    version_indexes = {index["name"] for index in inspector.get_indexes("harness_versions")}
    assert "ix_harness_versions_package" in version_indexes

    audit_columns = {col["name"] for col in inspector.get_columns("harness_alias_audit_log")}
    assert {
        "id",
        "package_id",
        "alias",
        "from_version_id",
        "to_version_id",
        "revision",
        "updated_at",
        "updated_by",
    } == audit_columns
    audit_checks = {
        check["name"] for check in inspector.get_check_constraints("harness_alias_audit_log")
    }
    assert "ck_harness_alias_audit_alias" in audit_checks
    assert "ck_harness_alias_audit_revision_pos" in audit_checks
    audit_indexes = {index["name"] for index in inspector.get_indexes("harness_alias_audit_log")}
    assert "ix_harness_alias_audit_alias" in audit_indexes


def test_migration_downgrade_removes_harness_registry(tmp_path: Path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migrate_downgrade.db').as_posix()}"
    _run_alembic(database_url, "upgrade", "head")
    # 0019+0020 are the harness migrations: downgrade below 0019 removes the
    # whole bounded context (downgrade -1 would only drop the audit table).
    _run_alembic(database_url, "downgrade", "0018_read_path_indexes")
    inspector = _inspect(database_url)
    tables = set(inspector.get_table_names())
    for table in HARNESS_TABLES:
        assert table not in tables, f"downgrade must drop {table}"
    # the compatibility schema from 0001..0018 survives
    assert "songs" in tables and "jobs" in tables


def test_store_metadata_matches_migrated_columns(tmp_path: Path) -> None:
    """Schema drift guard: the SQLite store mapping mirrors migration 0019."""
    from audio_platform_ops_api.persistence import HarnessRegistryStore

    database_url = f"sqlite:///{(tmp_path / 'migrate_drift.db').as_posix()}"
    _run_alembic(database_url, "upgrade", "head")

    store = HarnessRegistryStore(database_url)
    migrated_columns = {}
    migrated = sa.create_engine(database_url)
    try:
        inspector = sa.inspect(migrated)
        for table in HARNESS_TABLES:
            migrated_columns[table] = {col["name"] for col in inspector.get_columns(table)}
    finally:
        migrated.dispose()

    for table in HARNESS_TABLES:
        store_table = getattr(store, table)
        store_columns = {col.name for col in store_table.columns}
        assert store_columns == migrated_columns[table], f"{table} drifted from migration 0019"
    store._engine.dispose()
