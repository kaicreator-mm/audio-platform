"""Add indexes for the queue and critical read paths.

Indexes are derived from the repository queries that actually run: eligible
job selection (P1-01 dispatch + stale-running), job listing cursors, the
song -> versions and asset -> version paths, activity timelines, eval/QC and
performance list filters.  No speculative indexes are added for queries that
do not exist.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018_read_path_indexes"
down_revision = "0017_integrity_constraints"
branch_labels = None
depends_on = None

# (index_name, table, columns)
INDEXES: list[tuple[str, str, list[str]]] = [
    # dispatch: state IN (...) AND rq_job_id IS NULL ORDER BY created_at, id
    ("ix_jobs_dispatchable", "jobs", ["state", "rq_job_id", "created_at"]),
    # stale-running recovery: state = 'running' AND heartbeat_at <= cutoff
    ("ix_jobs_stale_running", "jobs", ["state", "heartbeat_at"]),
    # list_jobs cursor pagination default ORDER BY created_at DESC
    ("ix_jobs_created", "jobs", ["created_at"]),
    # list_versions: WHERE work_id ORDER BY created_at, id
    ("ix_versions_work", "track_versions", ["work_id", "created_at", "id"]),
    # asset -> version reverse lookups (version_assets)
    ("ix_version_assets_asset", "version_assets", ["asset_id"]),
    # list_activities: WHERE song_id ORDER BY occurred_at, id
    ("ix_activities_song", "activities", ["song_id", "occurred_at"]),
    # list_ratings / eval objective reads by run
    ("ix_eval_ratings_run", "eval_ratings", ["run_id"]),
    # list_eval_runs state filter
    ("ix_eval_runs_state", "eval_runs", ["state"]),
    # performer task lists by song
    ("ix_performer_tasks_song", "performer_tasks", ["song_id"]),
    # performance order lists by version
    ("ix_performance_orders_version", "performance_orders", ["version_id"]),
]


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name == "sqlite":
        # The local SQLite profile owns its indexes in `_define_tables`.
        return
    inspector = sa.inspect(conn)
    existing = (
        {index["name"] for index in inspector.get_indexes("jobs")}
        | {
            index["name"]
            for table in ("track_versions", "version_assets", "activities")
            for index in inspector.get_indexes(table)
        }
        | {
            index["name"]
            for table in ("eval_ratings", "eval_runs", "performer_tasks", "performance_orders")
            for index in inspector.get_indexes(table)
        }
    )
    for name, table, columns in INDEXES:
        if name not in existing:
            op.create_index(name, table, columns)


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name == "sqlite":
        return
    for name, _table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=None)  # name lookup is enough
