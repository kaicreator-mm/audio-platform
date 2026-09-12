# ADR-0025: Internal application scope and authorization

Status: accepted — 2026-08-27 by repository owner (scope authority)

## Context

The upgrade document describes an internal operation console that is larger than the
repository's current Phase 0 validation and Phase 1 scaffolding milestone. Technical
implementation must not silently authorize subjective evaluation, synthetic voice,
performer-rights, or pilot work.

## Proposed decision

- Authorize Upgrade 0 through Upgrade 6 as internal-tool engineering work, subject to
  the HCD gates in execution plan 0003.
- Keep Phase 2 QC and performer work behind `HUMAN-01`; keep synthetic voice behind
  `HUMAN-VOICE-01`; keep the 20–100 song pilot behind `HUMAN-PILOT-01`.
- Limit the product to an intranet operator console and CLI for the Burmese-music
  vertical. Public API, customer accounts, billing, marketplace, mobile, Kubernetes,
  and multi-tenant SaaS behavior are outside this authorization.
- Treat the repository-owner-authorized `D:/Music/MM` directory as the external
  read-only Burmese music source root. Import still requires an exact hashed manifest;
  directory authorization does not provide human ratings or pilot run authorization.
- Retain the current WSGI API, DB-API adapters, outbox/Temporal bridge, and Phase 0/1
  evidence until explicit transition tasks prove compatibility and authorize removal.

## Consequences

The technical platform can be built without fabricating human evidence. Scope and the
parallel compatibility window are accepted; provider, infrastructure, evaluation,
rights, and pilot gates remain independently enforceable.

## Evidence

The complete proposal is `docs/product-specs/internal-app/scope-contract.md`; gate
state is recorded in `docs/exec-plans/active/0003-internal-app-gates.toml`.
