# ADR-0026: Internal application runtime and package boundary

Status: accepted

## Context

The current dependency-free WSGI application is intentionally small and does not
provide the FastAPI, worker, persistence, or web-console boundaries required by the
internal application. Replacing it in place would couple migration risk to new scope.

## Decision

- Add separate composition roots at `apps/ops-api`, `apps/worker`, and `apps/ops-web`.
- Use FastAPI/ASGI for the internal API, RQ for short Redis-backed execution, React/Vite
  for the browser, and settings loaded only at composition roots.
- Keep domain behavior in `burmese_music.application`; transport and worker packages
  translate DTOs and invoke application commands.
- Treat the already-running external Compose project `v2` as read-only infrastructure.
  Repository code never owns its lifecycle.
- Retain `apps/api` during the compatibility period. Removal or routing cutover requires
  a separate transition task and compatibility evidence.
- Freeze dependency and environment details in the hash-protected HCD-02 contract and
  exact lockfiles.

## Consequences

New work receives clear import and startup ownership while existing API behavior stays
available. There are temporarily two application entry points by design.

## Evidence

`docs/product-specs/internal-app/runtime-contract.md` is the executable decision
contract for HCD-02.
