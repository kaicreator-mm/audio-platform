Schema: audio-platform.internal-app-decision/v1
Gate: HCD-05
Status: accepted
Accepted by: Repository owner (architecture authority)
Accepted at: 2026-08-27T20:21:15+06:30
Decision reference: adr/0029-internal-app-access.md

# Internal application access contract

## Exact values

Authentication is `Authorization: Bearer` with a random per-operator token of
at least 32 bytes. The API stores only SHA-256 token hashes loaded from the
OS access-controlled JSON file named by `AUDIO_PLATFORM_OPERATOR_TOKEN_HASHES_FILE`.
That file maps each lowercase hash to one existing operator ID and is never
served, logged, committed, or copied into web assets. Hash comparison is
constant-time. Disabled or missing operators fail authentication.

The browser keeps the bearer token in React memory only. It is lost on reload,
logout, tab close, or 401; it is never stored in LocalStorage, SessionStorage,
IndexedDB, a URL, service worker cache, or cookie. Token rotation atomically
replaces the hash file and restarts only repository-owned API processes.

Roles are `viewer`, `operator`, `reviewer`, and `admin`. `/api/status` is public,
unaudited liveness. `/api/system/health` and all remaining routes are protected.
Permissions are cumulative in that order. Viewer may call protected GET routes
except performer-task reads, which require reviewer.
Operator may call song creation, upload-session/import, analysis, active-version
selection, export, diagnosis, eval-run creation, and human-gated generation.
Reviewer additionally calls finalize, rating, eval close, QC submit, and reads
performer tasks. Admin additionally cancels/retries jobs. Every route not named
here is deny-by-default until this contract is reaccepted. Generation also
requires its HUMAN gates.

## Interfaces and states

`TokenVerifier.verify(raw_token) -> Identity` returns `operator_id`, `role`, and
`credential_fingerprint` or raises `Unauthenticated`. Authorization is an
explicit route dependency `require_roles(allowed_roles)` and defaults to no
allowed role. Application commands receive the verified operator ID and
authorization intent; repositories never infer identity from global state.

The browser shell states are `signed_out`, `verifying`, `signed_in`,
`forbidden`, and `expired`. It verifies by calling one protected read route; no
session-creation endpoint or authentication cookie exists.

Every write, rating, export, cancel, retry, finalize, generation request, and
object-cleanup approval emits an append-only audit event with operator, action,
resource, correlation ID, timestamp, and safe structured details. Failed auth
records a redacted security log but no forged operator audit row.

Presigned upload/download requires resource authorization before URL creation.
Upload sessions bind operator, song, exact content hash, size, media type, object
key, expiry, and capability. Downloads bind operator, asset, disposition, and
expiry. Expiry is 15 minutes; URLs are single-resource and HTTPS outside tests.

## Errors and failure policy

Missing/malformed/unknown/disabled credentials return 401 `unauthenticated`.
Known identity with insufficient role returns 403 `forbidden`. No response says
whether a token hash or protected resource exists. CORS permits exactly
`AUDIO_PLATFORM_ALLOWED_ORIGIN`; other origins receive no CORS headers.

Because authentication uses an Authorization header and no cookies, protected
routes reject credential cookies and CSRF tokens are not used. All state-changing
routes reject browser simple-content types and require JSON. Secrets, auth
headers, hash-file content, cookies, raw media, presigned query strings, database
URLs, and provider bodies are redacted from logs/errors.

## Persistence and transaction owner

The external hash file owns credential material; PostgreSQL `operators` owns
identity status/role and `audit_events` owns durable action history. The request
loads identity before opening the application unit of work. Application writes
and their success audit commit together. Authentication failure does not open a
domain transaction.

## Exact files and commands

Security implementation and tests are limited to HCD-05-dependent DB, API, WEB,
OPS, OBJ, APP, and PH2 rows in plan 0003. Required focused commands include:

```text
uv run pytest tests/internal_app/test_ops_api_auth.py -q
uv run pytest tests/internal_app/test_ops_api_audit.py -q
uv run pytest tests/internal_app/security/test_ops_api_security.py -q
pnpm --dir apps/ops-web test --run src/security/security-regressions.test.tsx
```

## Acceptance fixtures

- Synthetic token/hash fixture covers valid, missing, malformed, unknown,
  disabled, rotated, and timing-safe comparison paths.
- Authorization matrix covers every exact route and role, including public
  liveness and protected health.
- Browser tests prove token absence from every persistence API, URL/history,
  DOM, error report, and build output.
- Upload/download tests prove operator/resource/hash/expiry binding and reject
  replay against another object.
- Log fixtures include representative secrets and prove complete redaction.
- Audit fixtures prove one immutable row per successful write and no provider
  secret or presigned URL in details.

## Compatibility and migration

This policy implements ADR-0024's injected identity seam for the internal app;
it does not change the current WSGI authenticator. Moving to an approved OIDC or
gateway identity later replaces only `TokenVerifier` and requires HCD-05
reacceptance plus the same authorization/audit fixtures. Existing tokens are not
migrated into PostgreSQL.

## Excluded choices

- Browser-persistent tokens, auth cookies, query-string credentials, plaintext
  token storage, wildcard CORS, role inference in UI, unaudited writes, provider
  secrets in DTOs/logs, and public deployment.

The repository owner accepts this least-privilege policy for the intranet-only
deployment. Public exposure, federated identity, authentication cookies, or a
different rotation mechanism requires HCD-05 reacceptance and the same
authorization, audit, redaction, and browser-persistence fixtures.
