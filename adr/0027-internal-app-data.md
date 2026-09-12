# ADR-0027: Internal application data and transaction model

Status: accepted

## Context

The existing `001_phase2_foundation.sql` preserves proven append-only lineage and
evidence invariants, but the internal application needs explicit relational models,
repositories, and migrations. A second independent schema truth would create drift.

## Decision

- PostgreSQL remains the authority for durable domain, job, audit, and evaluation
  state; object storage holds blobs and Redis holds disposable execution state.
- Bridge the existing 001 SQL as Alembic revision 0001 without rewriting it, then use
  the linear 0002–0014 migration chain named in execution plan 0003. Revisions
  0013 and 0014 are additive runtime/upload-storage fields and preserve the
  earlier schema contract.
- Use SQLAlchemy 2 declarative models and synchronous Psycopg transactions inside an
  explicit unit of work. Application ports do not expose ORM sessions.
- Keep immutable versions, operations, artifacts, evidence, ratings, and audit records
  append-only. Lifecycle/status records are the only mutable records named by the
  contract.
- One application command owns one outer database transaction. Nested units of work
  are rejected; external object/provider calls are never performed while a transaction
  is open.

## Consequences

Fresh and upgraded databases follow one deterministic migration chain. Existing 001
data remains readable, and repository behavior is testable without leaking SQLAlchemy
into the domain.

## Evidence

`docs/product-specs/internal-app/data-contract.md` freezes schema, repository, error,
ordering, idempotency, and migration details for HCD-03.
