# ADR-0034 — Standalone-first runtime

Status: Accepted  
Date: 2026-09-12

## Decision

SQLite + local filesystem + database-backed jobs are the complete default Audio Platform runtime.
PostgreSQL and S3 are optional adapters. Redis/RQ are not part of the required execution path.
Playwright is an optional browser-release smoke dependency, not a runtime requirement.

## Consequences

- The primary release gate must pass with SQLite.
- PostgreSQL-specific behavior keeps its own optional integration gate.
- Job state in the database is authoritative; executors claim rows atomically.
- No core module may import Redis/RQ.
- `internal` describes access/security posture, not an infrastructure bundle.
