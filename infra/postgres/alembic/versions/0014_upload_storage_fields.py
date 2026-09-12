"""Persist object-store and multipart state for upload sessions.

The initial upload-session migration created only the local path/token fields.
The internal application now writes the content-addressed object before import,
so PostgreSQL must retain the logical bucket, object key, provider multipart
handle, completed part manifest, expiry and optimistic revision as well.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_upload_storage_fields"
down_revision = "0013_job_runtime_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Defaults keep rows created by the original 0010 schema readable while
    # the additive migration runs.  Defaults are removed immediately so all
    # new values are supplied by the application command.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns("upload_sessions")}
    additions = {
        "bucket": sa.Column(
            "bucket",
            sa.String(length=200),
            nullable=False,
            server_default="reference-ingestion",
        ),
        "object_key": sa.Column("object_key", sa.Text(), nullable=False, server_default=""),
        "object_uri": sa.Column("object_uri", sa.Text(), nullable=True),
        "multipart_upload_id": sa.Column(
            "multipart_upload_id", sa.String(length=300), nullable=True
        ),
        "completed_parts_json": sa.Column(
            "completed_parts_json", sa.Text(), nullable=False, server_default="[]"
        ),
        "expires_at": sa.Column(
            "expires_at",
            sa.String(length=40),
            nullable=False,
            # Keep the additive migration portable across the local SQLite
            # profile and PostgreSQL.  Existing rows are legacy sessions and
            # are treated as immediately eligible for expiry by the service;
            # newly-created sessions always receive an explicit RFC3339 value.
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        "revision": sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
    }
    for name, column in additions.items():
        if name not in existing:
            op.add_column("upload_sessions", column)
    # SQLite cannot ALTER COLUMN to drop a default without rebuilding the
    # table.  Defaults are harmless in the local profile and new application
    # writes always provide explicit values, so only remove them on Postgres.
    if bind.dialect.name != "sqlite":
        for column in (
            "bucket",
            "object_key",
            "completed_parts_json",
            "expires_at",
            "revision",
        ):
            if column not in existing:
                op.alter_column("upload_sessions", column, server_default=None)

    # The accepted job contract includes the moment a committed row became
    # queue-visible. Keep this additive and portable so an already-migrated
    # deployment can observe DB-first enqueue without rewriting job rows.
    job_columns = {column["name"] for column in inspector.get_columns("jobs")}
    if "queued_at" not in job_columns:
        op.add_column("jobs", sa.Column("queued_at", sa.String(length=40), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {column["name"] for column in inspector.get_columns("upload_sessions")}
    for name in (
        "revision",
        "expires_at",
        "completed_parts_json",
        "multipart_upload_id",
        "object_uri",
        "object_key",
        "bucket",
    ):
        if name in existing:
            op.drop_column("upload_sessions", name)
    job_columns = {column["name"] for column in inspector.get_columns("jobs")}
    if "queued_at" in job_columns:
        op.drop_column("jobs", "queued_at")
