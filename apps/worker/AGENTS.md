# Worker instructions

Scope: `apps/worker/**`.

The database is authoritative; SQLite is the default and PostgreSQL is optional.

v1.5 replay/shadow/knowledge-sync jobs must reuse current dispatch/reconciliation/idempotency patterns.
Do not introduce another queue/workflow engine. Cairn/dx outages become retry/deferred work and must not
invalidate ACTIVE local Harness execution.
