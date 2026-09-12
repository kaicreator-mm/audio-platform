# Internal intranet app runbook

This runbook starts the repository-owned API and operator console against the
already-running external service project. It does not start, stop, recreate or
inspect secret values from that project.

## Configuration boundary

The deployment operator supplies `AUDIO_PLATFORM_*` variables in the process
environment. Do not copy `D:\\Data\\Docker\\citylink\\v2\\.env` into the
repository, print it, or put its values in logs/results. The accepted external
Compose project is:

```text
Compose: D:\\Data\\Docker\\citylink\\v2\\docker-compose.yml
Project: v2
```

Only these read-only checks are appropriate when troubleshooting the external
services:

```powershell
docker compose -p v2 -f 'D:\\Data\\Docker\\citylink\\v2\\docker-compose.yml' config --services
docker compose -p v2 -f 'D:\\Data\\Docker\\citylink\\v2\\docker-compose.yml' ps
docker ps --filter 'label=com.docker.compose.project=v2'
```

The API needs a PostgreSQL URL and may use Redis in `rq` mode. SeaweedFS
credentials and endpoint are only configured when the selected storage adapter
is enabled; the current local-media profile stores files under the configured
data directory and never exposes credentials to the browser.

## Start the API

From the repository root, set values in the current PowerShell session. Use a
secret manager or operator-managed environment for real credentials; the token
below is only a development placeholder and must not be committed:

```powershell
$env:AUDIO_PLATFORM_ENVIRONMENT = 'internal'
$env:AUDIO_PLATFORM_DATABASE_URL = 'postgresql+psycopg://<operator-supplied-url>'
$env:AUDIO_PLATFORM_REDIS_URL = 'redis://<operator-supplied-url>'
$env:AUDIO_PLATFORM_S3_ENDPOINT_URL = 'https://<operator-supplied-seaweed-host>'
$env:AUDIO_PLATFORM_S3_ACCESS_KEY_ID = '<operator-supplied-access-key>'
$env:AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY = '<operator-supplied-secret>'
$env:AUDIO_PLATFORM_S3_ADDRESSING_STYLE = 'path'
$env:AUDIO_PLATFORM_S3_ASSET_BUCKET = 'audio-assets'
$env:AUDIO_PLATFORM_S3_ARTIFACT_BUCKET = 'audio-artifacts'
$env:AUDIO_PLATFORM_OPERATOR_TOKEN_HASHES_FILE = 'C:\\ProgramData\\audio-platform\\operator-token-hashes.json'
$env:AUDIO_PLATFORM_MUSIC_ROOT = 'D:\\Music\\MM'
$env:AUDIO_PLATFORM_DATA_DIR = 'runtime/internal-app'
$env:AUDIO_PLATFORM_JOB_MODE = 'rq' # use 'inline' for the offline profile
# Do not set AUDIO_PLATFORM_DEV_TOKEN for the internal profile. The hash file
# must map SHA-256(token) to the provisioned operator id (normally
# `operator_local`), for example: {"<64 lowercase hex>": "operator_local"}.
uv run alembic -c alembic.ini upgrade head
uv run uvicorn audio_platform_ops_api.app:create_app --factory --host 127.0.0.1 --port 8000
```

For the offline developer profile only, set `AUDIO_PLATFORM_ENVIRONMENT=development`
and an explicit `AUDIO_PLATFORM_DEV_TOKEN` of at least 32 characters instead of
using the operator hash file.

If the existing database already contains the unchanged Phase 2 foundation,
follow the accepted bridge procedure in
`docs/product-specs/internal-app/data-contract.md` before the first upgrade:
signature-check it, stamp `0001_phase2_foundation_baseline`, and then run the
command above. Alembic migrations are append-only and never drop compatibility
tables.

## Start the operator console

In a second terminal:

```powershell
pnpm --dir apps/ops-web install --frozen-lockfile
pnpm --dir apps/ops-web dev --host 127.0.0.1 --port 5173
```

Vite proxies `/api` to `http://127.0.0.1:8000` in development. The bearer token
is held only in tab memory. Sign out or close the tab to remove it.

## Smoke checks

```powershell
Invoke-WebRequest http://127.0.0.1:8000/api/status | Select-Object -ExpandProperty StatusCode
Invoke-WebRequest http://127.0.0.1:8000/api/system/health -Headers @{ Authorization = 'Bearer <token>' } | Select-Object -ExpandProperty StatusCode
uv run python scripts/check_ops_openapi.py
pnpm --dir apps/ops-web test:run
pnpm --dir apps/ops-web build
```

A degraded health response is expected when Redis is not configured for the
inline profile. A missing decoder makes waveform/metadata analysis unavailable
and is reported as a capability error; no guessed media values are persisted.

## Scope and stop points

The MVP supports factual scan/import, manual song creation, browser upload with
content-hash verification, immutable versions, metadata analysis, waveform
inspection, version selection/finalization, authorized export, jobs and
operational views. Evaluation ratings, benchmark evidence, provider/model
promotion, synthetic voice, performer tasks and rights decisions remain
independently human-gated and fail-closed. Do not change those gates to make a
smoke check pass.
