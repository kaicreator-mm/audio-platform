Schema: audio-platform.internal-app-decision/v1
Gate: HCD-04
Status: accepted
Accepted by: Repository owner (architecture authority)
Accepted at: 2026-08-27T20:21:15+06:30
Decision reference: adr/0028-internal-app-jobs.md

# Internal application job contract

## Exact values

Job kinds are exactly `analysis.version` and `voice.generate`; their queues are
respectively `analysis` and `generation`. Analysis is local/idempotent with
`max_attempts=3` and retry delays of 5 then 30 seconds. `voice.generate` has
`max_attempts=1`; no automatic paid retry is permitted without provider-owner
acceptance of the exact binding and provider idempotency behavior.

Job states are `created`, `queued`, `running`, `succeeded`, `failed`, and
`cancelled`. `cancel_requested` is an orthogonal durable flag. RQ job ID equals
the PostgreSQL job ID. RQ serializer accepts only JSON-compatible canonical
payloads; pickled domain or credential objects are forbidden. Default local job
timeout is 900 seconds and result TTL is 3600 seconds; PostgreSQL result state
has no Redis TTL.

## Interfaces and states

Allowed transitions are:

```text
created -> queued
queued -> running | cancelled
running -> succeeded | failed
running + cancel_requested -> cancelled at the next safe checkpoint
failed -> queued only through an authorized retry command
```

`succeeded` and `cancelled` are immutable terminal states. `failed` is a durable
attempt outcome that may transition to `queued` only through an explicit retry
while the retry budget permits. Retry keeps the same durable job ID, increments
`attempt_count`, clears safe transient error fields, and keeps the original
payload hash. A changed payload requires a new job ID and idempotency key.

`enqueue_job(command, uow) -> Job` writes the job plus enqueue-intent activity
in PostgreSQL. `dispatch_pending(limit=100) -> DispatchReport` publishes only
committed `created` jobs then conditionally transitions them to `queued`.
`run_job(job_id) -> None` locks and transitions the row, invokes one application
handler, and records the terminal result. `reconcile_jobs(now, limit=100)`
re-enqueues committed jobs missing from Redis and marks an interrupted running
attempt failed with `worker_lost` only after a 20-minute heartbeat lease expires.

Cancellation is cooperative. Queue cancellation prevents start; running local
jobs check before each side effect and before commit. Provider calls that cannot
be cancelled finish observation but their result is not published as success
after an accepted cancellation.

## Errors and failure policy

Stable codes are `invalid_job_kind`, `invalid_transition`, `idempotency_conflict`,
`dependency_unavailable`, `worker_lost`, `cancelled`, `timeout`,
`handler_failed`, `provider_rejected`, and `provider_outcome_unknown`.
Unexpected exceptions are redacted and stored as `handler_failed` with a
correlation ID; traceback text stays in redacted logs only.

Redis loss never changes PostgreSQL success/failure truth. Reconciliation does
not infer completion from a missing RQ entry. `provider_outcome_unknown` is not
automatically retried because a paid side effect may already have occurred.

## Persistence and transaction owner

The application command owns creation of the job and enqueue intent. The
dispatcher reads committed rows in a separate transaction. A worker owns short
transactions for claim, heartbeat, and terminal transition; it performs CPU,
object-store, or provider work outside an open database transaction. Completion
commands atomically write domain results, exactly one output version when
required, artifact links, activity/audit, and job success.

## Exact files and commands

Files, predecessors, and targeted tests are exactly `LUN-JOB-01` through
`LUN-JOB-14`, `LUN-APP-04/05/15`, and `LUN-API-10/11/18` in plan 0003.
Canonical local commands are:

```text
uv run python -m audio_platform_worker.main
uv run pytest tests/internal_app/test_worker_reconciliation.py -q
uv run pytest tests/internal_app/e2e/test_worker_restart.py -q
uv run pytest tests/internal_app/e2e/test_redis_execution_loss.py -q
```

## Acceptance fixtures

- Duplicate enqueue before/after publish creates one PostgreSQL job and one RQ
  ID.
- Crash after database commit but before enqueue is repaired by reconciliation.
- Worker loss after claim expires the lease and follows the retry budget.
- Redis execution loss leaves terminal PostgreSQL rows unchanged and reconstructs
  only non-terminal local work.
- Cancel-before-start and cancel-at-checkpoint end in `cancelled` without domain
  completion writes.
- Paid-call fixture proves one attempt and `provider_outcome_unknown` blocks
  automatic retry; no live provider is called.

## Compatibility and migration

New internal jobs do not publish existing `StageEvent` outbox entries or start
Temporal workflows. Existing outbox and `TemporalStageStarter` callers remain
unchanged during the parallel compatibility period. A later transition task
must migrate or retain each caller explicitly before retirement.

## Excluded choices

- Redis as durable job truth, arbitrary Python serialization, unbounded retry,
  mutation of terminal jobs, automatic paid retry, provider calls inside a DB
  transaction, and silent replacement of existing outbox/Temporal behavior.

The repository owner accepts this local execution and recovery policy. Paid
provider work remains unavailable behind `HUMAN-VOICE-01`; if later enabled,
the default remains one attempt and no automatic retry. Any broader provider-
specific idempotency or retry policy requires HCD-04 reacceptance.
