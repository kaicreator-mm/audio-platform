"""Enforce durable integrity constraints on app-owned tables.

The application already validates these invariants in Python; this migration
moves them into PostgreSQL so they cannot silently regress.  Every constraint
is preceded by a violation scan that fails the migration with a precise count
when historic data would violate it — never silently repairing ambiguous
production rows.  The local SQLite profile keeps its schema in
``burmese_music.persistence`` (``_define_tables``), which carries the same
CHECK constraints for deterministic tests; SQLite cannot ALTER-ADD CHECK/FK so
those are skipped here.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017_integrity_constraints"
down_revision = "0016_dispatch_lease_fields"
branch_labels = None
depends_on = None

_JOB_STATE_SQL = "state IN ('created', 'queued', 'running', 'succeeded', 'failed', 'cancelled')"
_UPLOAD_STATE_SQL = (
    "state IN ('created', 'uploading', 'completed', 'imported', 'expired', 'complete')"
)

CHECKS: list[tuple[str, str, str]] = [
    ("songs", "ck_songs_status", "status IN ('draft', 'active')"),
    ("songs", "ck_songs_revision_nonneg", "revision >= 0"),
    ("songs", "ck_songs_size_nonneg", "size_bytes IS NULL OR size_bytes >= 0"),
    ("assets", "ck_assets_size_nonneg", "size_bytes >= 0"),
    ("assets", "ck_assets_sample_rate_nonneg", "sample_rate_hz IS NULL OR sample_rate_hz >= 0"),
    ("assets", "ck_assets_frame_count_nonneg", "frame_count IS NULL OR frame_count >= 0"),
    ("jobs", "ck_jobs_state", _JOB_STATE_SQL),
    ("jobs", "ck_jobs_attempts_nonneg", "attempt_count >= 0"),
    ("jobs", "ck_jobs_max_attempts_positive", "max_attempts >= 1"),
    ("jobs", "ck_jobs_progress_range", "progress >= 0 AND progress <= 100"),
    ("upload_sessions", "ck_uploads_state", _UPLOAD_STATE_SQL),
    ("upload_sessions", "ck_uploads_revision_nonneg", "revision >= 0"),
    ("upload_sessions", "ck_uploads_size_nonneg", "size_bytes >= 0"),
]

# (child_table, column, parent_table, constraint_name)
FOREIGN_KEYS: list[tuple[str, str, str, str]] = [
    ("songs", "active_version_id", "track_versions", "fk_songs_active_version"),
    ("songs", "created_by", "operators", "fk_songs_operator"),
    ("assets", "created_by", "operators", "fk_assets_operator"),
    ("jobs", "requested_by", "operators", "fk_jobs_operator"),
    ("upload_sessions", "song_id", "songs", "fk_uploads_song"),
    ("upload_sessions", "operator_id", "operators", "fk_uploads_operator"),
    ("upload_sessions", "asset_id", "assets", "fk_uploads_asset"),
    ("activities", "song_id", "songs", "fk_activities_song"),
    ("activities", "operation_id", "transform_operations", "fk_activities_operation"),
    ("transform_operations", "output_version_id", "track_versions", "fk_operations_output_version"),
    ("operation_inputs", "operation_id", "transform_operations", "fk_operation_inputs_operation"),
    ("operation_inputs", "version_id", "track_versions", "fk_operation_inputs_version"),
    ("version_assets", "version_id", "track_versions", "fk_version_assets_version"),
    ("version_assets", "asset_id", "assets", "fk_version_assets_asset"),
    ("version_artifacts", "version_id", "track_versions", "fk_version_artifacts_version"),
    ("version_artifacts", "artifact_id", "artifact_blobs", "fk_version_artifacts_artifact"),
    ("version_lifecycle", "version_id", "track_versions", "fk_version_lifecycle_version"),
    ("eval_runs", "created_by", "operators", "fk_eval_runs_operator"),
    ("eval_objectives", "run_id", "eval_runs", "fk_eval_objectives_run"),
    ("eval_evidence_bindings", "run_id", "eval_runs", "fk_eval_evidence_bindings_run"),
    ("eval_ratings", "run_id", "eval_runs", "fk_eval_ratings_run"),
    ("qc_results", "version_id", "track_versions", "fk_qc_results_version"),
    ("qc_results", "submitted_by", "operators", "fk_qc_results_operator"),
    ("performer_tasks", "song_id", "songs", "fk_performer_tasks_song"),
    ("performance_orders", "version_id", "track_versions", "fk_performance_orders_version"),
    ("performance_orders", "performer_task_id", "performer_tasks", "fk_performance_orders_task"),
    ("performance_orders", "created_by", "operators", "fk_performance_orders_operator"),
]


def _sqlite(conn: sa.engine.Connection) -> bool:
    return conn.dialect.name == "sqlite"


def upgrade() -> None:
    conn = op.get_bind()
    if _sqlite(conn):
        # The local SQLite profile owns its schema in `_define_tables`, which
        # already expresses these CHECK constraints; SQLite cannot ALTER-ADD
        # CHECK/FK constraints.
        return
    inspector = sa.inspect(conn)
    for table, name, expression in CHECKS:
        existing = {constraint["name"] for constraint in inspector.get_check_constraints(table)}
        if name in existing:
            continue
        violations = conn.execute(
            sa.text(f"SELECT COUNT(*) FROM {table} WHERE NOT ({expression})")
        ).scalar_one()
        if violations:
            raise RuntimeError(
                f"constraint {name} would reject {violations} existing rows in {table}; "
                "resolve the violating rows before upgrading"
            )
        op.create_check_constraint(name, table, expression)
        inspector = sa.inspect(conn)
    for child, column, parent, name in FOREIGN_KEYS:
        existing = {
            constraint["name"]
            for constraint in inspector.get_foreign_keys(child)
            if constraint.get("name")
        }
        if name in existing:
            continue
        if parent not in inspector.get_table_names():
            continue
        violations = conn.execute(
            sa.text(
                f"SELECT COUNT(*) FROM {child} WHERE {column} IS NOT NULL "
                f"AND {column} NOT IN (SELECT id FROM {parent})"
            )
        ).scalar_one()
        if violations:
            raise RuntimeError(
                f"foreign key {name} would reject {violations} orphan rows in {child}.{column}; "
                "resolve the violating rows before upgrading"
            )
        op.create_foreign_key(
            name,
            child,
            parent,
            [column],
            ["id"],
        )
        inspector = sa.inspect(conn)


def downgrade() -> None:
    conn = op.get_bind()
    if _sqlite(conn):
        return
    for child, _column, _parent, name in reversed(FOREIGN_KEYS):
        if child not in sa.inspect(conn).get_table_names():
            continue
        if any(
            constraint.get("name") == name
            for constraint in sa.inspect(conn).get_foreign_keys(child)
        ):
            op.drop_constraint(name, child, type_="foreignkey")
    for table, name, _expression in reversed(CHECKS):
        if any(
            constraint["name"] == name
            for constraint in sa.inspect(conn).get_check_constraints(table)
        ):
            op.drop_constraint(name, table, type_="check")
