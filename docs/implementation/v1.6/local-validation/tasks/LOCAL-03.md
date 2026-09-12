# LOCAL-03 — SQLite release profile

Class: `required`

Depends on: `LOCAL-01`

## Required work
- Create fresh SQLite DB and alembic upgrade head.
- Run SQLite integration/recovery/job concurrency gates.
- Exercise local-files upload/job lifecycle.

## Acceptance gates
- Fresh DB reaches 0021/head; no Redis service; recovery/atomic claim pass.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-03.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-03.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
