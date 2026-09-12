"""Create the append-only Harness alias audit log (P0-09).

The registry keeps only the CURRENT ``(package, alias) -> version`` pointer;
"who moved which alias from what to when" is a separate audit concern
(P0-05 ``AliasAuditLog`` port, wired to SQL here). The table is strictly
append-only:

- no UPDATE/DELETE path exists in the store;
- PostgreSQL additionally rejects both with a trigger (mirroring the
  write-once snapshot guard from 0019). SQLite profiles rely on the
  application-level append-only surface.

The local SQLite profile mirrors tables/constraints/indexes in the store's
``_define_tables``.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020_harness_alias_audit"
down_revision = "0019_harness_registry"
branch_labels = None
depends_on = None

_ALIAS_KIND_SQL = "alias IN ('active', 'shadow', 'candidate')"

_APPEND_ONLY_GUARD = """
CREATE FUNCTION harness_alias_audit_guard_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'harness_alias_audit_log is append-only';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_harness_alias_audit_append_only
BEFORE UPDATE OR DELETE ON harness_alias_audit_log
FOR EACH ROW EXECUTE FUNCTION harness_alias_audit_guard_append_only();
"""


def _sqlite(conn: sa.engine.Connection) -> bool:
    return conn.dialect.name == "sqlite"


def upgrade() -> None:
    conn = op.get_bind()
    op.create_table(
        "harness_alias_audit_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("package_id", sa.String(length=200), nullable=False),
        sa.Column("alias", sa.String(length=40), nullable=False),
        sa.Column("from_version_id", sa.String(length=300), nullable=True),
        sa.Column("to_version_id", sa.String(length=300), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.String(length=40), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(_ALIAS_KIND_SQL, name="ck_harness_alias_audit_alias"),
        sa.CheckConstraint("revision >= 1", name="ck_harness_alias_audit_revision_pos"),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["harness_packages.package_id"],
            name="fk_harness_alias_audit_package",
        ),
    )
    op.create_index(
        "ix_harness_alias_audit_alias",
        "harness_alias_audit_log",
        ["package_id", "alias", "revision"],
    )
    if not _sqlite(conn):
        conn.exec_driver_sql(_APPEND_ONLY_GUARD)


def downgrade() -> None:
    conn = op.get_bind()
    if not _sqlite(conn):
        conn.exec_driver_sql("DROP TRIGGER IF EXISTS trg_harness_alias_audit_append_only")
        conn.exec_driver_sql("DROP FUNCTION IF EXISTS harness_alias_audit_guard_append_only()")
    op.drop_index("ix_harness_alias_audit_alias", table_name="harness_alias_audit_log")
    op.drop_table("harness_alias_audit_log")
