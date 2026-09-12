"""Persist worker progress, leases and RQ identity in the PostgreSQL job row."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_job_runtime_fields"
down_revision = "0012_performer_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # These fields are additive so an existing internal deployment can migrate
    # without rewriting durable job state.  The application treats a missing
    # heartbeat as unknown rather than guessing that a worker is alive.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns("jobs")}
    additions = {
        "progress": sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        "started_at": sa.Column("started_at", sa.String(length=40), nullable=True),
        "finished_at": sa.Column("finished_at", sa.String(length=40), nullable=True),
        "heartbeat_at": sa.Column("heartbeat_at", sa.String(length=40), nullable=True),
        "rq_job_id": sa.Column("rq_job_id", sa.String(length=200), nullable=True),
    }
    for name, column in additions.items():
        if name not in existing:
            op.add_column("jobs", column)
    if "progress" not in existing:
        op.alter_column("jobs", "progress", server_default=None)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns("jobs")}
    for name in ("rq_job_id", "heartbeat_at", "finished_at", "started_at", "progress"):
        if name in existing:
            op.drop_column("jobs", name)
