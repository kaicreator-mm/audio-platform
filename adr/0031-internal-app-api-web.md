# ADR-0031: Internal API and web contract

Status: accepted

## Context

The target document names API groups and pages but does not freeze concrete verbs,
transport shapes, generated-client behavior, or UI states. Those omissions would force
leaf tasks to make cross-cutting interface choices.

## Decision

- FastAPI's generated OpenAPI document is the transport source of truth; the checked-in
  snapshot and generated TypeScript client must be deterministic and drift-checked.
- Routes use the `/api` prefix, explicit request/response DTOs, stable error codes,
  and cursor pagination. A leaf owns one route module or one later extension to that
  module; closely related list/detail or lifecycle verbs may share the same leaf when
  the plan names every verb and one invariant/test file covers them.
- Pydantic DTOs contain no domain behavior. Routers call
  `burmese_music.application` commands/queries through injected dependencies.
- The web app uses generated DTOs, a fixed route map, explicit loading/empty/error/
  forbidden states, and no provider secrets or raw token persistence.
- Generation routes and pages are absent from the registered API/client until both
  human generation gates are accepted.
- Access and object-transfer mechanisms remain governed by HCD-05 and HCD-06; accepting
  this transport contract does not accept those security or live-capability gates.

## Consequences

API and web leaf tasks can implement fixed interfaces independently. Security-sensitive
routes still cannot dispatch until their co-owned gates pass.

## Evidence

`docs/product-specs/internal-app/api-web-contract.md` is the executable HCD-07
contract.
