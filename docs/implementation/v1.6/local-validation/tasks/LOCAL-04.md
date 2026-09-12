# LOCAL-04 — PostgreSQL optional backend

Class: `optional`

Depends on: `LOCAL-01`

## Required work
- Use disposable PostgreSQL.
- Run PostgreSQL integration, constraints, indexes, Harness persistence and concurrent job claim.

## Acceptance gates
- Same application semantics as SQLite; PostgreSQL-specific gates pass.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-04.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-04.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
