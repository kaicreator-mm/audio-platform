# ADR-0024: API, identity and quota boundary

Status: accepted

## Context

Phase 3 needs a web-facing entry point, but account creation, identity
providers, billing and commercial quota values are product/operations concerns.
Hard-coding any of those into a vertical would create a migration and security
problem. The platform already has provider-neutral adapters for storage and
workflow execution.

## Decision

- Add a small `audio_platform_api` composition-root package. It may import
  platform adapters, but it must not import the Burmese vertical or decide
  diagnostic/rights policy.
- Expose a WSGI-compatible JSON API and static readiness page with no required
  third-party runtime dependency. Deployments may wrap it with their selected
  server/framework later.
- Accept a verified `Identity` from an injected `Authenticator`. The included
  HS256 verifier is for local/gateway tests only; production identity comes
  from an approved OIDC/JWT provider and a secret manager.
- Model quotas as integer resource units with explicit tenant/resource limits.
  Reservation is atomic and keyed by `operation_id`; commit consumes units,
  release returns them, and retries are idempotent. No default limit or billing
  interpretation is shipped.

## Consequences

- API tests can run without accounts, external identity providers or cloud
  credentials.
- The same identity/quota mechanics can be backed by the Postgres adapters.
- Product owners still need to choose tenant membership, retention, quota
  resources and billing policy before production rollout.

## Revisit when

- an OIDC provider and token claims are approved for production;
- product defines quotas, billing and retention;
- a deployment selects an ASGI/WSGI server and observability stack.
