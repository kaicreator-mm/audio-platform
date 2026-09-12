"""Frozen Alembic DDL for the internal application.

Migration revisions call these helpers instead of importing the live
repository mapping.  The mapping in ``burmese_music.persistence`` is a query
adapter; it is not allowed to change the shape of an already-released
migration.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


def create_table_if_missing(name: str, *columns: sa.Column, **kwargs: object) -> None:
    if name not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(name, *columns, **kwargs)


def foundation() -> None:
    create_table_if_missing(
        "track_versions",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("work_id", sa.String(200), nullable=False),
        sa.Column("assets_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    create_table_if_missing(
        "transform_operations",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("type", sa.String(200), nullable=False),
        sa.Column("output_version_id", sa.String(200), nullable=False),
        sa.Column("execution_record_id", sa.String(200)),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("output_version_id"),
    )
    create_table_if_missing(
        "operation_inputs",
        sa.Column("operation_id", sa.String(200), primary_key=True),
        sa.Column("role", sa.String(120), primary_key=True),
        sa.Column("version_id", sa.String(200), nullable=False),
    )
    create_table_if_missing(
        "artifact_blobs",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("cache_key", sa.String(64), unique=True, nullable=False),
        sa.Column("type", sa.String(120), nullable=False),
        sa.Column("producer", sa.String(200), nullable=False),
        sa.Column("model_checkpoint", sa.Text(), nullable=False),
        sa.Column("preprocessing_version", sa.String(120), nullable=False),
        sa.Column("input_audio_hash", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.String(120), nullable=False),
        sa.Column("payload_uri", sa.Text(), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    create_table_if_missing(
        "version_artifacts",
        sa.Column("version_id", sa.String(200), primary_key=True),
        sa.Column("artifact_id", sa.String(200), primary_key=True),
        sa.Column("type", sa.String(120), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
    )
    create_table_if_missing(
        "version_lifecycle",
        sa.Column("version_id", sa.String(200), primary_key=True),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    create_table_if_missing(
        "eval_evidence",
        sa.Column("spec_id", sa.String(200), primary_key=True),
        sa.Column("spec_hash", sa.String(64), primary_key=True),
        sa.Column("candidate", sa.String(300), primary_key=True),
        sa.Column("run_id", sa.String(200), primary_key=True),
        sa.Column("dataset_hash", sa.String(64), nullable=False),
        sa.Column("result_hash", sa.String(64), nullable=False),
        sa.Column("run_ref", sa.Text(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def operators() -> None:
    create_table_if_missing(
        "operators",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("handle", sa.String(200), unique=True, nullable=False),
        sa.Column("display_name", sa.String(300), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )


def songs() -> None:
    create_table_if_missing(
        "songs",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("active_version_id", sa.String(200)),
        sa.Column("created_by", sa.String(200), nullable=False),
        sa.Column("source_root", sa.Text()),
        sa.Column("relative_path", sa.Text()),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("content_hash", sa.String(64)),
        sa.Column("media_type", sa.String(120)),
        sa.Column("media_metadata_json", sa.Text()),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )


def assets_and_links() -> None:
    create_table_if_missing(
        "assets",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("kind", sa.String(80), nullable=False),
        sa.Column("object_uri", sa.Text(), unique=True, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("sample_rate_hz", sa.Integer()),
        sa.Column("frame_count", sa.Integer()),
        sa.Column("source_path", sa.Text()),
        sa.Column("metadata_json", sa.Text()),
        sa.Column("created_by", sa.String(200), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    create_table_if_missing(
        "version_assets",
        sa.Column("version_id", sa.String(200), primary_key=True),
        sa.Column("role", sa.String(120), primary_key=True),
        sa.Column("asset_id", sa.String(200), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )


def activities() -> None:
    create_table_if_missing(
        "activities",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("song_id", sa.String(200), nullable=False),
        sa.Column("operation_id", sa.String(200)),
        sa.Column("kind", sa.String(120), nullable=False),
        sa.Column("actor_id", sa.String(200)),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.String(40), nullable=False),
    )


def jobs_and_audit() -> None:
    create_table_if_missing(
        "jobs",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("kind", sa.String(80), nullable=False),
        sa.Column("queue", sa.String(80), nullable=False),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("idempotency_key", sa.String(300), unique=True, nullable=False),
        sa.Column("operation_id", sa.String(200)),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("result_json", sa.Text()),
        sa.Column("error_code", sa.String(80)),
        sa.Column("error_message", sa.Text()),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("correlation_id", sa.String(128), nullable=False),
        sa.Column("requested_by", sa.String(200), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("queued_at", sa.String(40)),
        sa.Column("started_at", sa.String(40)),
        sa.Column("finished_at", sa.String(40)),
        sa.Column("heartbeat_at", sa.String(40)),
        sa.Column("rq_job_id", sa.String(200)),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    create_table_if_missing(
        "audit_events",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("operator_id", sa.String(200)),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource_type", sa.String(120), nullable=False),
        sa.Column("resource_id", sa.String(200), nullable=False),
        sa.Column("correlation_id", sa.String(128)),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.String(40), nullable=False),
    )


def eval_runs_and_evidence() -> None:
    create_table_if_missing(
        "eval_runs",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("spec_id", sa.String(200), nullable=False),
        sa.Column("spec_hash", sa.String(64), nullable=False),
        sa.Column("candidate", sa.String(300), nullable=False),
        sa.Column("dataset_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("result_json", sa.Text()),
        sa.Column("passed", sa.Boolean()),
        sa.Column("created_by", sa.String(200), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("closed_at", sa.String(40)),
    )
    create_table_if_missing(
        "eval_objectives",
        sa.Column("run_id", sa.String(200), primary_key=True),
        sa.Column("metric_id", sa.String(200), primary_key=True),
        sa.Column("required_coverage", sa.Integer(), nullable=False),
        sa.Column("required_raters", sa.Integer(), nullable=False),
        sa.Column("threshold_json", sa.JSON(), nullable=False),
    )
    create_table_if_missing(
        "eval_evidence_bindings",
        sa.Column("run_id", sa.String(200), primary_key=True),
        sa.Column("spec_id", sa.String(200), primary_key=True),
        sa.Column("spec_hash", sa.String(64), primary_key=True),
        sa.Column("candidate", sa.String(300), primary_key=True),
        sa.Column("evidence_run_id", sa.String(200), primary_key=True),
    )


def ratings() -> None:
    create_table_if_missing(
        "eval_ratings",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("run_id", sa.String(200), nullable=False),
        sa.Column("item_id", sa.String(200), nullable=False),
        sa.Column("metric_id", sa.String(200), nullable=False),
        sa.Column("rater_id", sa.String(200), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )


def upload_sessions() -> None:
    create_table_if_missing(
        "upload_sessions",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("operator_id", sa.String(200), nullable=False),
        sa.Column("song_id", sa.String(200), nullable=False),
        sa.Column("filename", sa.String(300), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("multipart", sa.Boolean(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("asset_id", sa.String(200)),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )


def qc_results() -> None:
    create_table_if_missing(
        "qc_results",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("version_id", sa.String(200), nullable=False),
        sa.Column("checks_json", sa.JSON(), nullable=False),
        sa.Column("submitted_by", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def performer_tasks() -> None:
    create_table_if_missing(
        "performer_tasks",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("song_id", sa.String(200), nullable=False),
        sa.Column("performer_ref", sa.String(300), nullable=False),
        sa.Column("rights_evidence_ref", sa.Text(), nullable=False),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def performance_orders() -> None:
    create_table_if_missing(
        "performance_orders",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column("version_id", sa.String(200), nullable=False),
        sa.Column("performer_task_id", sa.String(200)),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("assignments_json", sa.JSON(), nullable=False),
        sa.Column("clone_licence_id", sa.String(300)),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
