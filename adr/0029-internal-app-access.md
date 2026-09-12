# ADR-0029: Internal application access and audit boundary

Status: accepted — 2026-08-27 by repository owner (architecture authority)

## Context

An intranet application still handles operator identity, sensitive media, provider
credentials, and destructive actions. The current injected identity seam does not
select a production login or browser-session policy.

## Proposed decision

- Authenticate a per-operator bearer token at the API boundary; keep it only in browser
  memory and never store it in browser persistence or cookies.
- Authorize actions with `viewer`, `operator`, `reviewer`, and `admin` roles; deny by
  default and audit every write, export, retry, cancellation, rating, and cleanup.
- Use same-origin requests with an Authorization header, no authentication cookie,
  no CSRF token, and one closed CORS origin. Revocation is token-hash removal plus a
  repository-owned API restart.
- Authorize upload and download against the requested object and operator before a
  short-lived presigned URL is issued.
- Redact credentials, cookies, authorization headers, presigned query strings, and raw
  audio from logs and errors.

## Consequences

This least-privilege interface is accepted for the intranet-only deployment. Public
exposure, federated identity, cookies, or a different rotation mechanism requires
reacceptance with the same authorization, audit, redaction, and persistence tests.

## Evidence

The complete proposal is `docs/product-specs/internal-app/access-contract.md`.
