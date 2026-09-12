# Ops-api Harness persistence instructions

Scope: `apps/ops-api/src/audio_platform_ops_api/persistence/**`.

SQLAlchemy infrastructure for the Harness registry bounded context (P0-03):
`HarnessRegistryStore`, `HarnessRegistryUnitOfWork`, scoped repositories
(`repositories/`, one per aggregate — never a grab-bag facade) and read
models. `packages/audio-harness` stays framework-neutral; the framework
adapter lives here.

- This package speaks canonical payload MAPPINGS and must NOT import
  `audio_harness` (ops-api may only import `adapters`/`burmese_music`, pinned
  by `tests/test_boundary.py`). Rows are bound back to contract records with
  `audio_harness.contracts.from_payload` by the contracts-owning application
  layer (P0-05/P0-09), which also translates the store's stable error codes
  (`duplicate_record` / `alias_revision_conflict` / `version_status_conflict`
  / `invalid_transition` / `snapshot_integrity`) onto the
  `audio_harness.persistence` error taxonomy.
- Rule conditions and snapshot payloads are opaque immutable JSON values:
  never re-serialize them into columns, never recompute content hashes here
  (one canonical encoder lives in the harness contracts).
- `harness_versions` identity is immutable (trigger-enforced on PostgreSQL,
  application CAS on SQLite); only `transition_version_status` may move
  `status`/`updated_at`, and only along the frozen lifecycle edges.
- Alias moves are compare-and-set on the `revision` token (0 = absent);
  revisions are registry-side state and never enter a contract payload.
- Schema is owned by Alembic (`infra/postgres/alembic`, migration
  `0019_harness_registry`, append-only); `create_schema()` is for the SQLite
  test profile only and must raise on any other dialect.
- The SQLite profile enforces foreign keys (`PRAGMA foreign_keys=ON`) and
  mirrors the migration's tables/constraints/indexes; keep them in sync
  (`tests/test_harness_persistence_migration.py` guards column drift).
