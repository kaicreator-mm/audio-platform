"""Remove broker-era job fields for the standalone DB-backed executor.

Redis/RQ is no longer part of the runtime contract. The jobs table itself is
both durable state and durable queue; atomic claim_job is the concurrency
boundary for API-local and optional DB polling workers.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0021_standalone_job_runtime"
down_revision = "0020_harness_alias_audit"
branch_labels = None
depends_on = None

_BROKER_COLUMNS = ("rq_job_id", "dispatch_owner", "dispatch_lease_at")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("jobs")}
    for index_name in ("ix_jobs_dispatchable", "ix_jobs_stale_running"):
        if index_name in indexes:
            op.drop_index(index_name, table_name="jobs")

    columns = {item["name"] for item in inspector.get_columns("jobs")}
    removable = [name for name in _BROKER_COLUMNS if name in columns]
    if removable:
        # batch mode works on SQLite by rebuilding the table and maps to direct
        # ALTER TABLE operations on PostgreSQL.
        with op.batch_alter_table("jobs") as batch:
            for name in removable:
                batch.drop_column(name)

    op.create_index(
        "ix_jobs_dispatchable",
        "jobs",
        ["created_at", "id"],
        sqlite_where=sa.text("state IN ('created','queued')"),
        postgresql_where=sa.text("state IN ('created','queued')"),
    )
    op.create_index(
        "ix_jobs_stale_running",
        "jobs",
        ["heartbeat_at", "created_at", "id"],
        sqlite_where=sa.text("state = 'running' AND heartbeat_at IS NOT NULL"),
        postgresql_where=sa.text("state = 'running' AND heartbeat_at IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("jobs")}
    for index_name in ("ix_jobs_dispatchable", "ix_jobs_stale_running"):
        if index_name in indexes:
            op.drop_index(index_name, table_name="jobs")

    columns = {item["name"] for item in inspector.get_columns("jobs")}
    with op.batch_alter_table("jobs") as batch:
        if "rq_job_id" not in columns:
            batch.add_column(sa.Column("rq_job_id", sa.String(length=200), nullable=True))
        if "dispatch_owner" not in columns:
            batch.add_column(sa.Column("dispatch_owner", sa.String(length=200), nullable=True))
        if "dispatch_lease_at" not in columns:
            batch.add_column(sa.Column("dispatch_lease_at", sa.String(length=40), nullable=True))

    op.create_index("ix_jobs_dispatchable", "jobs", ["state", "rq_job_id", "created_at"])
    op.create_index("ix_jobs_stale_running", "jobs", ["state", "heartbeat_at"])
