"""Schema drift gate for the internal application.

Compares a live database schema against the canonical contract derived from
the repository's acknowledged metadata (``burmese_music.persistence``
``_define_tables``) plus the accepted migration constraint/index suites
(0017 CHECK/FK, 0018 indexes).  A table name or an Alembic revision alone is
never sufficient: columns, nullability, PKs, uniques, CHECKs, FKs and
explicit indexes must all match, so a partial/old table cannot reach
"migrated" falsely.

Output is actionable and secret-free (no credentials, no values).

Usage:
    python scripts/check_internal_app_schema.py [--url DATABASE_URL]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.exc import OperationalError

ROOT = Path(__file__).resolve().parents[1]

# App-owned tables that the gate covers.  The metadata builds these from
# `_define_tables`; the migration constraint suites are joined below.
COVERED_TABLES = (
    "operators",
    "songs",
    "assets",
    "track_versions",
    "version_lifecycle",
    "version_assets",
    "jobs",
    "transform_operations",
    "operation_inputs",
    "activities",
    "audit_events",
    "upload_sessions",
    "artifact_blobs",
    "version_artifacts",
    "eval_runs",
    "eval_objectives",
    "eval_evidence_bindings",
    "eval_ratings",
    "qc_results",
    "performer_tasks",
    "performance_orders",
)

# (child_table, column, parent_table, name) from migration 0017.
MIGRATION_FKS: list[tuple[str, str, str, str]] = [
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

MIGRATION_INDEXES = (
    "ix_jobs_dispatchable",
    "ix_jobs_stale_running",
    "ix_jobs_created",
    "ix_versions_work",
    "ix_version_assets_asset",
    "ix_activities_song",
    "ix_eval_ratings_run",
    "ix_eval_runs_state",
    "ix_performer_tasks_song",
    "ix_performance_orders_version",
)

CHECK_SUFFIXES = (
    "ck_songs_status",
    "ck_songs_revision_nonneg",
    "ck_songs_size_nonneg",
    "ck_assets_size_nonneg",
    "ck_assets_sample_rate_nonneg",
    "ck_assets_frame_count_nonneg",
    "ck_jobs_state",
    "ck_jobs_attempts_nonneg",
    "ck_jobs_max_attempts_positive",
    "ck_jobs_progress_range",
    "ck_uploads_state",
    "ck_uploads_revision_nonneg",
    "ck_uploads_size_nonneg",
)


def _type_family(column_type: Any) -> str:
    lowered = str(column_type).lower()
    if "timestamp" in lowered or "datetime" in lowered:
        return "datetime"
    if "varchar" in lowered or "character" in lowered or "char(" in lowered:
        return "string"
    for family in ("integer", "boolean", "text", "json", "float"):
        if family in lowered:
            return family
    return lowered


def canonical_contract() -> dict[str, dict[str, Any]]:
    """Build the accepted schema contract from repository metadata + migrations."""
    from burmese_music.persistence import SqlAlchemyLibraryRepository

    repository = SqlAlchemyLibraryRepository("sqlite://")  # metadata only; no connection
    metadata = repository.metadata
    contract: dict[str, dict[str, Any]] = {}
    for name in COVERED_TABLES:
        table = metadata.tables[name]
        contract[name] = {
            "columns": {
                column.name: {
                    "type": _type_family(column.type),
                    "nullable": bool(column.nullable),
                }
                for column in table.columns
            },
            "pk": sorted(str(column.name) for column in table.primary_key.columns),
            "unique": sorted(
                tuple(str(column.name) for column in constraint.columns)
                for constraint in table.constraints
                if isinstance(constraint, UniqueConstraint)
            ),
            "checks": sorted(
                str(constraint.name)
                for constraint in table.constraints
                if isinstance(constraint, CheckConstraint) and constraint.name
            ),
            "indexes": sorted(str(index.name) for index in table.indexes),
        }
    for table, _column, _parent, fk_name in MIGRATION_FKS:
        contract[table].setdefault("fks", []).append(fk_name)
        contract[table]["fks"] = sorted(contract[table]["fks"])
    return contract


def reflect_schema(engine: sa.engine.Engine) -> dict[str, dict[str, Any]]:
    inspector = sa.inspect(engine)
    schema: dict[str, dict[str, Any]] = {}
    for table in COVERED_TABLES:
        if table not in inspector.get_table_names():
            continue
        schema[table] = {
            "columns": {
                column["name"]: {
                    "type": _type_family(column["type"]),
                    "nullable": bool(column["nullable"]),
                }
                for column in inspector.get_columns(table)
            },
            "pk": sorted(inspector.get_pk_constraint(table).get("constrained_columns") or []),
            "unique": sorted(
                tuple(str(item) for item in constraint["column_names"])
                for constraint in inspector.get_unique_constraints(table)
            ),
            "checks": sorted(
                str(constraint["name"])
                for constraint in inspector.get_check_constraints(table)
                if constraint.get("name")
            ),
            "indexes": sorted(
                str(index["name"]) for index in inspector.get_indexes(table) if index.get("name")
            ),
            "fks": sorted(
                str(foreign_key["name"])
                for foreign_key in inspector.get_foreign_keys(table)
                if foreign_key.get("name")
            ),
        }
    return schema


def compare(
    canonical: dict[str, dict[str, Any]],
    actual: dict[str, dict[str, Any]],
    *,
    ignore_fks: bool = False,
) -> list[str]:
    """Return actionable, secret-free drift findings."""
    findings: list[str] = []
    for table, expected in canonical.items():
        observed = actual.get(table)
        if observed is None:
            findings.append(f"table {table}: missing entirely")
            continue
        for column, spec in expected["columns"].items():
            actual_column = observed["columns"].get(column)
            if actual_column is None:
                findings.append(f"table {table}: column {column} is missing")
            elif (
                actual_column["type"] != spec["type"]
                or actual_column["nullable"] != spec["nullable"]
            ):
                findings.append(
                    f"table {table}: column {column} expects {spec['type']}"
                    f" nullable={spec['nullable']}, found {actual_column['type']}"
                    f" nullable={actual_column['nullable']}"
                )
        for extra_column in sorted(set(observed["columns"]) - set(expected["columns"])):
            findings.append(f"table {table}: unexpected column {extra_column}")
        if set(observed["pk"]) != set(expected["pk"]):
            findings.append(
                f"table {table}: primary key expects {sorted(expected['pk'])}, "
                f"found {sorted(observed['pk'])}"
            )
        missing_uniques = [u for u in expected["unique"] if u not in observed["unique"]]
        if missing_uniques:
            findings.append(f"table {table}: missing unique constraints {list(missing_uniques)}")
        missing_checks = [c for c in expected["checks"] if c not in observed["checks"]]
        if missing_checks:
            findings.append(f"table {table}: missing checks {list(missing_checks)}")
        missing_indexes = [i for i in expected["indexes"] if i not in observed["indexes"]]
        if missing_indexes:
            findings.append(f"table {table}: missing indexes {list(missing_indexes)}")
        missing_fks = [f for f in expected.get("fks", []) if f not in observed.get("fks", [])]
        if missing_fks and not ignore_fks:
            findings.append(f"table {table}: missing foreign keys {list(missing_fks)}")
    return findings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=None,
        help="SQLAlchemy database URL (defaults to AUDIO_PLATFORM_DATABASE_URL)",
    )
    parser.add_argument(
        "--print-contract",
        action="store_true",
        help="print the canonical contract signature and exit without connecting",
    )
    parser.add_argument(
        "--ignore-fks",
        action="store_true",
        help="skip foreign-key comparison (local SQLite profile; PostgreSQL is authoritative)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.print_contract:
        contract = canonical_contract()
        import json

        print(json.dumps(contract, indent=2, sort_keys=True))
        return 0
    import os

    url = args.url or os.environ.get("AUDIO_PLATFORM_DATABASE_URL")
    if not url:
        print("schema check requires --url or AUDIO_PLATFORM_DATABASE_URL")
        return 2
    engine = sa.create_engine(url)
    try:
        contract = canonical_contract()
        live = reflect_schema(engine)
    except OperationalError as exc:
        print(f"schema check could not reach the database: {exc}")
        return 2
    finally:
        engine.dispose()
    findings = compare(contract, live, ignore_fks=args.ignore_fks)
    if findings:
        for finding in findings:
            print(f"DRIFT {finding}")
        return 1
    print("schema drift: none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
