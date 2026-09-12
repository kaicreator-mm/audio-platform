Schema: audio-platform.internal-app-decision/v1
Gate: HCD-02
Status: accepted
Accepted by: Sol (technical owner)
Accepted at: 2026-08-27T19:10:46+06:30
Decision reference: adr/0026-internal-app-runtime.md

# Internal application runtime contract

## Exact values

- Python remains `>=3.11`; Python 3.14 is supported but not required.
- Python direct pins: `fastapi==0.141.1`, `uvicorn==0.52.4`,
  `SQLAlchemy==2.0.52`, `alembic==1.19.1`, `psycopg[binary]==3.3.4`,
  `redis==8.1.0`, `rq==2.11.0`, and `pydantic-settings==2.15.0`.
- Python test transport pin is `httpx==0.28.1`.
- Web direct pins: `react==19.2.8`, `react-dom==19.2.8`,
  `react-router-dom==7.18.2`, `vite==8.2.2`, `typescript==7.0.2`,
  `vitest==4.1.11`, `@vitejs/plugin-react==6.1.0`,
  `@testing-library/react==16.3.2`, `@types/react==19.2.18`,
  `@types/react-dom==19.2.5`, `@testing-library/user-event==14.6.6`,
  `@testing-library/jest-dom==7.0.1`, `jsdom==30.0.1`,
  `openapi-typescript==7.13.0`, and `@playwright/test==1.62.1`.
- Toolchain is Node.js `24.18.0` and pnpm `11.10.0`, the versions observed in
  the accepted workspace. `packageManager` records `pnpm@11.10.0`.
- `uv.lock` and `apps/ops-web/pnpm-lock.yaml` are the sole exact transitive
  dependency records. A direct pin change requires an HCD-02 revision.
- Runtime package/import roots are exactly:
  `apps/ops-api/src/audio_platform_ops_api`,
  `apps/worker/src/audio_platform_worker`, `apps/ops-web`,
  `packages/adapters/src/adapters/runtime`,
  `verticals/burmese-music/src/burmese_music/application`, and
  `verticals/burmese-music/src/burmese_music/persistence`.
- API binds `127.0.0.1:8000` by default. Web development binds
  `127.0.0.1:5173`. Neither default exposes a public interface.
- No ops API, worker, or web container image is selected in plan 0003; these are
  local repository-owned processes. External service image observations belong
  only to pending HCD-08, so HCD-02 accepts no floating image tag or digest.

Required environment names are `AUDIO_PLATFORM_DATABASE_URL`,
`AUDIO_PLATFORM_REDIS_URL`, `AUDIO_PLATFORM_S3_ENDPOINT_URL`,
`AUDIO_PLATFORM_S3_REGION`, `AUDIO_PLATFORM_S3_ACCESS_KEY_ID`,
`AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY`, `AUDIO_PLATFORM_S3_ADDRESSING_STYLE`,
`AUDIO_PLATFORM_S3_ASSET_BUCKET`, `AUDIO_PLATFORM_S3_ARTIFACT_BUCKET`,
`AUDIO_PLATFORM_OPERATOR_TOKEN_HASHES_FILE`,
`AUDIO_PLATFORM_ALLOWED_ORIGIN`, `AUDIO_PLATFORM_LOG_LEVEL`, and
`AUDIO_PLATFORM_ENVIRONMENT`. The environment value is one of
`development`, `test`, or `internal`.

Settings validation is exact:

| Name | Requirement and allowed value |
| --- | --- |
| `AUDIO_PLATFORM_DATABASE_URL` | Required `postgresql+psycopg` URL with non-empty database name |
| `AUDIO_PLATFORM_REDIS_URL` | Required `redis` or `rediss` URL with explicit database number |
| `AUDIO_PLATFORM_S3_ENDPOINT_URL` | Required absolute `http` URL in development/test or `https` URL in internal |
| `AUDIO_PLATFORM_S3_REGION` | Optional; default `us-east-1`; non-empty visible ASCII |
| `AUDIO_PLATFORM_S3_ACCESS_KEY_ID` | Required non-empty secret value |
| `AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY` | Required non-empty secret value |
| `AUDIO_PLATFORM_S3_ADDRESSING_STYLE` | Optional; exactly `path`; default `path` |
| `AUDIO_PLATFORM_S3_ASSET_BUCKET` | Required lowercase S3-compatible bucket name |
| `AUDIO_PLATFORM_S3_ARTIFACT_BUCKET` | Required lowercase S3-compatible bucket name distinct from asset bucket |
| `AUDIO_PLATFORM_OPERATOR_TOKEN_HASHES_FILE` | Required existing regular file outside the repository in `internal`; synthetic fixture file allowed in test |
| `AUDIO_PLATFORM_ALLOWED_ORIGIN` | Required single absolute `http` URL in development/test or `https` URL in internal; no wildcard, path, query, or fragment |
| `AUDIO_PLATFORM_LOG_LEVEL` | Optional `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`; default `INFO` |
| `AUDIO_PLATFORM_ENVIRONMENT` | Required `development`, `test`, or `internal` |

Bucket names are 3 through 63 characters, begin and end with an alphanumeric
character, and otherwise contain lowercase letters, digits, dots, or hyphens.

## Interfaces and states

- `audio_platform_ops_api.app:create_app() -> FastAPI` is the zero-argument
  Uvicorn factory. It loads settings and constructs lazy dependencies but makes
  no network connection; dependency probes run in lifespan startup.
- `audio_platform_ops_api.app:build_app(settings, container) -> FastAPI` is the
  injected test/composition factory. Module import performs no network,
  filesystem, database, Redis, or S3 connection.
- `audio_platform_worker.main:create_worker(settings, container) -> rq.Worker`
  is the worker factory. Module import has the same no-I/O rule.
- Composition roots create settings, database engine/session factory, Redis
  connection, object-store adapter, repositories, and application services.
- Routers and RQ functions depend on `burmese_music.application`; they do not
  contain domain decisions or import ORM model modules directly.
- Startup states are `starting`, `ready`, and `stopping`. Readiness is true
  only after configuration validation and required dependency probes succeed.
- The API and worker are repository-owned local processes. PostgreSQL, Redis,
  and SeaweedFS belong to the already-running external Compose project `v2`.

## Errors and failure policy

- Missing or malformed required settings raise `SettingsError` before a local
  process reports ready. Error text names the environment variable but never
  includes its value.
- Dependency connection failures raise typed adapter errors and make readiness
  fail; imports and liveness remain available.
- Secrets, database URLs, Redis URLs, authorization headers, cookies, and
  presigned query strings are redacted from exceptions and structured logs.
- No composition root retries startup indefinitely. The caller owns restart
  policy; startup exits non-zero after one bounded probe sequence.

## Persistence and transaction owner

The ops API owns request-scoped application units of work. The worker owns one
application unit of work per claimed job transition. SQLAlchemy sessions do not
cross router, application-command, or job-function boundaries. Redis and S3 are
never treated as transaction participants and never become durable truth.

## Exact files and commands

Dependency edits are limited to the exact `LUN-DB-01`, `LUN-JOB-01`,
`LUN-API-01`, and `LUN-WEB-01` write sets in execution plan 0003. Startup and
import paths are the exact task rows under DOC, INF, API, WEB, and JOB.

Canonical runtime commands after their tasks complete are:

```text
uv run uvicorn audio_platform_ops_api.app:create_app --factory --host 127.0.0.1 --port 8000
uv run python -m audio_platform_worker.main
pnpm --dir apps/ops-web run dev --host 127.0.0.1 --port 5173
uv run alembic -c alembic.ini upgrade head
```

The repository validation sequence remains the Windows-equivalent sequence in
`README.md`; no task substitutes a Compose lifecycle command.

## Acceptance fixtures

- Import tests patch socket creation and prove all three Python import roots
  perform no external I/O.
- Settings tests cover one complete redacted test configuration, every missing
  required variable, invalid URL/addressing/environment values, and secret
  exclusion from `repr`, exception strings, and logs.
- Toolchain tests assert the direct pins above and deterministic lockfile
  regeneration.
- Startup tests use injected fakes; live external services are exercised only
  by HCD-08-authorized E2E fixtures.

## Compatibility and migration

`apps/api/src/audio_platform_api` remains supported and unchanged during this
upgrade. Ops API uses a new package name and does not take over an existing
route. The DB-API PostgreSQL adapters, outbox dispatcher, and optional Temporal
starter remain available to existing callers. Retirement or traffic cutover is
a separate Sol transition task with characterization tests and rollback.

The external `D:/Data/Docker/citylink/v2/docker-compose.yml` and sibling `.env`
are read-only runtime sources. Repository `infra/compose.yaml` is neither an
input nor a lifecycle source for this upgrade.

## Excluded choices

- Replacing `apps/api` in place.
- Domain behavior in FastAPI routers, RQ jobs, React components, or ORM models.
- Import-time settings or external connections.
- Repository ownership of external Compose lifecycle.
- Temporal for new internal-app jobs, Kubernetes, public hosting, customer
  identity, billing, and multi-tenant SaaS behavior.
