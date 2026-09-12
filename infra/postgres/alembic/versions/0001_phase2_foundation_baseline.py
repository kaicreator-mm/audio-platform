"""Bridge the existing Phase 2 foundation without rewriting it."""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0001_phase2_foundation_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        root = Path(__file__).resolve().parents[4]
        sql = (root / "infra" / "postgres" / "001_phase2_foundation.sql").read_text(
            encoding="utf-8"
        )
        connection.exec_driver_sql(sql)
    else:
        # SQLite is a local developer profile; use the same frozen migration
        # DDL (never the live repository mapping) for deterministic tests.
        from infra.postgres.alembic.ddl import foundation

        foundation()


def downgrade() -> None:
    # The bridge is intentionally non-destructive. Existing foundation rows
    # may be shared by the legacy adapters and are never dropped by Alembic.
    pass
