# ADR-0028: Internal application job execution

Status: accepted — 2026-08-27 by repository owner (architecture authority)

## Context

The target application selects Redis/RQ for short execution while PostgreSQL must
remain the durable authority. Paid provider retries cannot be chosen from software
convenience alone.

## Proposed decision

- Persist a PostgreSQL job and enqueue intent before publishing an RQ job.
- Use separate `analysis` and `generation` queues with the state machine and recovery
  rules in the HCD-04 contract. Waveform projection remains part of analysis and asset
  export remains a synchronous authorization/presign operation.
- Treat Redis as reconstructible execution state; reconcile missing queue entries from
  PostgreSQL without inventing successful work.
- Do not start Temporal workflows for new internal-app jobs. Retain the existing bridge
  during compatibility migration.
- Automatically retry only local, side-effect-free, idempotent stages. A paid provider
  call receives no automatic retry unless its accountable provider owner accepts the
  exact provider/model/use-case/idempotency binding.

## Consequences

Crash recovery is deterministic for local work. Generation and other paid calls remain
blocked by `HUMAN-VOICE-01`; when absent, the accepted behavior is fail-closed with no
automatic paid retry. Provider-specific expansion requires reacceptance.

## Evidence

The full Sol technical proposal is `docs/product-specs/internal-app/job-contract.md`.
