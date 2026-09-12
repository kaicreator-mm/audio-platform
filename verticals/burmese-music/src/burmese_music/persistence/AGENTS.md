# Burmese-music persistence instructions

Scope: this directory.

SQLAlchemy repositories implement application ports and database invariants; no music/Rule policy in persistence.
Migrations are append-only. Preserve optimistic concurrency, FK/unique/check constraints and deterministic ordering.

v1.5 Harness persistence should use scoped repositories/UoW, not add methods to the giant compatibility repository
unless a temporary migration step is explicitly owned by a Task.
