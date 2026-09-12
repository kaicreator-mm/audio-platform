# Internal intranet app rollback runbook

This runbook covers a rollback of repository-owned processes only. PostgreSQL,
Redis, SeaweedFS, their volumes, and the external Compose project remain
running and are never rollback targets.

## Preconditions

1. Record the current application revision and the last known-good revision in
   the change record.
2. Confirm that the database and object-store configuration still matches the
   accepted HCD-08 external runtime. Use only the read-only checks in
   `internal-app-deploy.md`.
3. Stop the rollout if the target revision requires a destructive migration,
   changes immutable object keys, or changes an accepted contract. Such a
   change needs a corrective migration or gate re-acceptance before rollout.

## Procedure

1. Stop only the local Vite, API, and worker processes. Do not run lifecycle
   commands against the external Compose project.
2. Check out or launch the last known-good repository revision in a separate
   working directory. Preserve the current working directory for recovery and
   audit.
3. Do not reverse database migrations. The application revision must remain
   forward-compatible with the current schema; schema repair is a separately
   reviewed forward migration.
4. Keep PostgreSQL rows and immutable asset/artifact objects intact. Redis is a
   reconstructible execution projection; queued work can be reconciled from
   PostgreSQL by the worker recovery pass.
5. Start the local API and worker using the operator-supplied
   `AUDIO_PLATFORM_*` environment, then run the bounded health and OpenAPI
   checks:

   ```powershell
   Invoke-WebRequest http://127.0.0.1:8000/api/status | Select-Object -ExpandProperty StatusCode
   Invoke-WebRequest http://127.0.0.1:8000/api/system/health -Headers @{ Authorization = 'Bearer <token>' } | Select-Object -ExpandProperty StatusCode
   uv run python scripts/check_ops_openapi.py
   ```

6. Inspect the job list for non-terminal rows and let the worker reconciliation
   pass requeue expired leases. Do not edit job rows directly.
7. Record the revision, health result, migration head, and any recovered job
   IDs in the change record. IDs are operational evidence and must not be put
   in metric labels or public responses.

## Abort and recovery

Abort when configuration validation, health, OpenAPI, or reconciliation fails.
Keep the known-good local processes stopped, preserve all database/object data,
and escalate with the safe error and correlation ID. Never widen the rollback
to external services or issue a global cache/object cleanup.

The synthetic rehearsal checker is:

```powershell
uv run python scripts/rehearse_internal_app_rollback.py --json
```

It proves that a newer record with additive fields is readable by the previous
reader contract and scans this runbook for forbidden destructive operations.
It is not production approval and does not claim an RPO/RTO.

