# ADR-0032: Internal application operations boundary

Status: accepted — 2026-08-27 by repository owner (architecture authority)

## Context

PostgreSQL, Redis, and SeaweedFS already run in an externally owned Compose project.
Repository automation must validate integration without taking over or damaging that
environment.

## Proposed decision

- Observe Compose project `v2` at `D:/Data/Docker/citylink/v2/docker-compose.yml` and
  its sibling environment file read-only; never run lifecycle or mutation commands.
- Restrict inspection to the approved project and service/container allowlist in the
  HCD-08 contract. Use isolated synthetic database, key prefix, and bucket fixtures.
- Start and stop only repository-owned API, worker, and browser-test processes.
- Record structured correlation IDs across API, job, operation, and audit events while
  redacting all secrets and presigned query strings.
- Require synthetic backup/restore and rollback rehearsals before rollout. Production
  recovery objectives and pilot destinations require infrastructure-owner approval.

## Consequences

Tests can use the running services without assuming their lifecycle. The recorded
intranet-local allowlist, synthetic backup objective, and local-process rollout are
accepted. Production recovery commitments and external lifecycle ownership remain out
of scope and require reacceptance if introduced.

## Evidence

The full Sol technical proposal is
`docs/product-specs/internal-app/operations-contract.md`.
