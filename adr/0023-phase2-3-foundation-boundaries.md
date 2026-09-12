# ADR-0023: Phase 2/3 foundation boundaries

Status: accepted

## Context

The scaffold intentionally stops before production persistence, workflow
execution, web accounts and quotas. The Phase-0 gates also still lack the
human-reviewed Burmese protocols and real candidate results required to promote
MIR, alignment, F0 or synthetic-voice bindings. Implementing all later-phase
surfaces as one abstraction would either invent product policy or bypass the
evidence and rights gates.

ADR-0005 already defines the control-flow shape: PostgreSQL owns long-lived
business state and a workflow engine runs short machine-scale stages. The
storage contract also distinguishes a non-versioned, short-lived ingestion
bucket from versioned primary/training buckets.

## Decision

Phase 2/3 work is delivered in three explicit tracks:

1. **Platform foundation first.** Implement versioned persistence and object
   storage behind adapters, with immutable content records, exact Evidence
   references, ingestion deletion audits and idempotent stage events.
2. **Product surface second.** Keep production authentication, tenancy,
   retention and quota semantics behind an explicit decision. A local,
   dependency-free API contract may verify tenant isolation and reservation
   mechanics with injected identities and explicitly configured limits, but it
   must not create accounts, choose an IdP or imply commercial defaults.
3. **Empirical/model work remains gated.** Production model bindings and
   Burmese melody/lyric/tone behavior require real data and human evaluation;
   no synthetic score or placeholder checkpoint can satisfy those gates.

The first foundation implementation is provider-neutral and Docker-testable.
It may use Postgres/S3-compatible/Temporal clients through adapters, but the
repository does not claim a production deployment until managed-service
availability, backup, retention and recovery objectives are measured.

## Consequences

- The Phase-0 plan remains active with its human/data work items.
- Later code can replace the local/test clients without changing domain models.
- A user-facing API cannot accidentally make an undecided recommendation,
  unlicensed clone or unproven provider executable.
- Phase-3 account/quota work has a deliberate stop point instead of a guessed
  billing model; local contract mechanics are testable without crossing it.

## Revisit when

- the first real evaluation evidence is available;
- authentication/tenant/quota requirements are approved;
- operations supplies hosting and recovery requirements for production.
