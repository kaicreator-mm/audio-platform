<##
.SYNOPSIS
    Start one repository-owned internal-app process with external v2 settings.

.DESCRIPTION
    Loads the canonical runtime variables from the external Compose .env via
    load_external_runtime_env.ps1, then starts the selected process.  The
    external Compose project is never started, stopped, or modified.
#>

param(
    [ValidateSet('migrate', 'api', 'worker', 'web', 'web-dev')]
    [string]$Service = 'api',
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173
)

. "$PSScriptRoot\load_external_runtime_env.ps1"

switch ($Service) {
    'migrate' {
        & uv run alembic -c alembic.ini upgrade head
    }
    'api' {
        & uv run uvicorn audio_platform_ops_api.app:create_app --factory --host 127.0.0.1 --port $ApiPort
    }
    'worker' {
        & uv run audio-platform-worker
    }
    'web' {
        # Production profile: one origin serves the built UI and the API.
        & pnpm --dir apps/ops-web build
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
        $env:AUDIO_PLATFORM_WEB_DIST_DIR = (Resolve-Path (Join-Path $PSScriptRoot '..\apps\ops-web\dist')).Path
        & uv run uvicorn audio_platform_ops_api.app:create_app --factory --host 127.0.0.1 --port $ApiPort
    }
    'web-dev' {
        # Developer profile: keep the local hot-reload workflow.
        & pnpm --dir apps/ops-web dev --host 127.0.0.1 --port $WebPort
    }
}

exit $LASTEXITCODE
