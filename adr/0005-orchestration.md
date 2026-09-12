# ADR-0005: Domain event → short workflow

Status: accepted

## Context

A production run spans hours to weeks and involves humans: generate → GPU
analysis → user chooses tomorrow → revise → send to performer → wait days →
performer uploads → automatic QC → possibly re-record → human confirms → mix.

An earlier draft said "multi-week human waits should not be a suspended
workflow, because of versioning cost". That reasoning was wrong as stated —
long-lived workflows are a first-class capability of durable execution engines,
which explicitly support second-to-year lifetimes. The real question is whether
we want to carry workflow versioning while the code changes weekly.

An earlier draft also said "Postgres state + Signal", which is incoherent on its
own: **a signal must have a workflow to be delivered to.**

## Decision

**Option B: domain event → short stage workflow.**

| Holder | Responsibility |
|---|---|
| PostgreSQL | long-lived business state (`PerformanceOrder` waiting days or weeks) |
| Workflow engine | machine-scale pipelines: canonicalise → separate → analyse → fingerprint; retries, timeouts, compensation, idempotency |
| `signal-with-start` | a domain event starts (or signals) a *short* stage workflow |

Concretely: `PerformanceOrder = waiting_for_performer` sits in Postgres for
three days. When the upload lands, that event starts `VocalQCWorkflow`. There is
no three-month `SongProductionWorkflow`.

## Phasing

Phases 1 and 1.5 need no queue at all — CLI, offline, synchronous. **The
decision point is phase 2**, and it costs real operations capacity in a
two-person team; managed hosting is the way to avoid that.
