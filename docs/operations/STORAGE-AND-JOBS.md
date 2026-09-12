# Storage and Jobs — v1.6

## Durable job model

The `jobs` table is both durable job truth and durable queue. Supported states remain database-owned.
API-local execution and an optional DB polling worker may observe the same row; atomic `claim_job` ensures a single winner.

Process loss is recovered by scanning pending rows and by requeuing stale `running` rows when heartbeat/retry policy permits.
Redis/RQ is intentionally absent.

## SQLite

SQLite is the standard runtime. File-backed connections enable foreign keys, WAL, busy timeout and `synchronous=NORMAL`.
This profile targets single-user/internal local production and bounded background concurrency.

## PostgreSQL

PostgreSQL is an optional backend for higher concurrency/multi-process deployments. PostgreSQL-only constraints/locking behavior receives separate integration evidence.

## Object storage

Local filesystem is default. S3-compatible storage is optional and lives behind the same provider-neutral object-store contract.
