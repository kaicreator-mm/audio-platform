"""Create the Harness registry: packages, versions, aliases, snapshots (P0-03).

Four tables of the new bounded context (A02/A12), kept strictly out of the
compatibility repository schema:

- ``harness_packages``: registry packages (mutable display metadata only).
- ``harness_versions``: immutable package versions. Identity
  (``version_id`` = ``package_id@semver``) and content columns can never be
  updated; only ``status``/``updated_at`` move, via the application's CAS
  transition along the frozen lifecycle edges. A BEFORE UPDATE trigger makes
  any identity-column UPDATE fail at the database level (P0-05 Do/Don't:
  "数据库层增加防止 immutable version update 的硬约束").
- ``harness_aliases``: mutable (package, alias) -> version pointers, one row
  per (package, alias) with a monotonic ``revision`` used as the
  optimistic-concurrency token. The composite FK to
  ``harness_versions(package_id, version_id)`` makes cross-package aliases
  structurally impossible.
- ``harness_snapshots``: write-once compiled snapshots. The full canonical
  payload (including rule conditions as opaque JSON values) is stored verbatim
  next to its extracted ``content_hash``; a trigger rejects any UPDATE, and a
  unique constraint pins one snapshot per content hash.

The local SQLite profile mirrors tables/constraints/indexes in the store's
``_define_tables`` (SQLite cannot install PL/pgSQL triggers; the immutability
guard there is the application-level CAS).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019_harness_registry"
down_revision = "0018_read_path_indexes"
branch_labels = None
depends_on = None

_VERSION_STATUS_SQL = (
    "status IN ('draft', 'proposed', 'reviewed', 'validated', 'shadow', 'active', 'deprecated')"
)
_VERSION_MODE_SQL = (
    "execution_mode IN ('advisory', 'assisted', 'auto_with_gates', 'rule_automated')"
)
_VERSION_RISK_SQL = "risk_level IN ('low', 'medium', 'high')"
_ALIAS_KIND_SQL = "alias IN ('active', 'shadow', 'candidate')"

_IMMUTABLE_VERSION_GUARD = """
CREATE FUNCTION harness_versions_guard_identity() RETURNS trigger AS $$
BEGIN
    IF NEW.version_id IS DISTINCT FROM OLD.version_id
       OR NEW.package_id IS DISTINCT FROM OLD.package_id
       OR NEW.version IS DISTINCT FROM OLD.version
       OR NEW.primitive_ids_json IS DISTINCT FROM OLD.primitive_ids_json
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN
        RAISE EXCEPTION 'harness_versions identity columns are immutable';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_harness_versions_identity_immutable
BEFORE UPDATE ON harness_versions
FOR EACH ROW EXECUTE FUNCTION harness_versions_guard_identity();
"""

_SNAPSHOT_GUARD = """
CREATE FUNCTION harness_snapshots_guard_write_once() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'harness_snapshots is write-once';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_harness_snapshots_write_once
BEFORE UPDATE ON harness_snapshots
FOR EACH ROW EXECUTE FUNCTION harness_snapshots_guard_write_once();
"""


def _sqlite(conn: sa.engine.Connection) -> bool:
    return conn.dialect.name == "sqlite"


def upgrade() -> None:
    conn = op.get_bind()
    op.create_table(
        "harness_packages",
        sa.Column("package_id", sa.String(length=200), primary_key=True),
        sa.Column("display_name", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("depends_on_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(length=40), nullable=False),
        sa.Column("updated_at", sa.String(length=40), nullable=False),
    )
    op.create_table(
        "harness_versions",
        sa.Column("version_id", sa.String(length=300), primary_key=True),
        sa.Column("package_id", sa.String(length=200), nullable=False),
        sa.Column("version", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("execution_mode", sa.String(length=40), nullable=False),
        sa.Column("risk_level", sa.String(length=40), nullable=False),
        sa.Column("primitive_ids_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(length=40), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("updated_at", sa.String(length=40), nullable=True),
        sa.UniqueConstraint("package_id", "version", name="uq_harness_versions_package_version"),
        sa.UniqueConstraint(
            "package_id", "version_id", name="uq_harness_versions_package_version_id"
        ),
        sa.CheckConstraint(_VERSION_STATUS_SQL, name="ck_harness_versions_status"),
        sa.CheckConstraint(_VERSION_MODE_SQL, name="ck_harness_versions_execution_mode"),
        sa.CheckConstraint(_VERSION_RISK_SQL, name="ck_harness_versions_risk_level"),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["harness_packages.package_id"],
            name="fk_harness_versions_package",
        ),
    )
    op.create_table(
        "harness_aliases",
        sa.Column("package_id", sa.String(length=200), primary_key=True),
        sa.Column("alias", sa.String(length=40), primary_key=True),
        sa.Column("version_id", sa.String(length=300), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.String(length=40), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.CheckConstraint(_ALIAS_KIND_SQL, name="ck_harness_aliases_alias"),
        sa.CheckConstraint("revision >= 0", name="ck_harness_aliases_revision_nonneg"),
        sa.ForeignKeyConstraint(
            ["package_id", "version_id"],
            ["harness_versions.package_id", "harness_versions.version_id"],
            name="fk_harness_aliases_version",
        ),
    )
    op.create_table(
        "harness_snapshots",
        sa.Column("snapshot_id", sa.String(length=200), primary_key=True),
        sa.Column("package_id", sa.String(length=200), nullable=False),
        sa.Column("version_id", sa.String(length=300), nullable=False),
        sa.Column("compiler_version", sa.String(length=100), nullable=False),
        sa.Column("compiled_at", sa.String(length=40), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.UniqueConstraint("content_hash", name="uq_harness_snapshots_content_hash"),
        sa.CheckConstraint("length(content_hash) = 64", name="ck_harness_snapshots_hash_len"),
        sa.ForeignKeyConstraint(
            ["package_id", "version_id"],
            ["harness_versions.package_id", "harness_versions.version_id"],
            name="fk_harness_snapshots_version",
        ),
    )
    op.create_index(
        "ix_harness_versions_package",
        "harness_versions",
        ["package_id", "created_at"],
    )
    op.create_index(
        "ix_harness_snapshots_version",
        "harness_snapshots",
        ["version_id", "compiled_at"],
    )
    op.create_index("ix_harness_aliases_version", "harness_aliases", ["version_id"])
    if not _sqlite(conn):
        # Hard immutability constraints (P0-05): the database itself rejects
        # identity-column updates on versions and any UPDATE on snapshots.
        # SQLite profiles rely on the application-level CAS guard.
        conn.exec_driver_sql(_IMMUTABLE_VERSION_GUARD)
        conn.exec_driver_sql(_SNAPSHOT_GUARD)


def downgrade() -> None:
    conn = op.get_bind()
    if not _sqlite(conn):
        conn.exec_driver_sql("DROP TRIGGER IF EXISTS trg_harness_snapshots_write_once")
        conn.exec_driver_sql("DROP TRIGGER IF EXISTS trg_harness_versions_identity_immutable")
        conn.exec_driver_sql("DROP FUNCTION IF EXISTS harness_snapshots_guard_write_once()")
        conn.exec_driver_sql("DROP FUNCTION IF EXISTS harness_versions_guard_identity()")
    op.drop_index("ix_harness_aliases_version", table_name="harness_aliases")
    op.drop_index("ix_harness_snapshots_version", table_name="harness_snapshots")
    op.drop_index("ix_harness_versions_package", table_name="harness_versions")
    op.drop_table("harness_snapshots")
    op.drop_table("harness_aliases")
    op.drop_table("harness_versions")
    op.drop_table("harness_packages")
