$ErrorActionPreference = "Stop"

$composeFile = Join-Path $PSScriptRoot "..\infra\compose.yaml"
$service = "postgres"

docker compose -f $composeFile up -d $service
try {
    $container = "infra-postgres-1"
    $healthy = $false
    for ($i = 0; $i -lt 30; $i++) {
        $state = docker inspect --format "{{.State.Health.Status}}" $container
        if ($state -eq "healthy") {
            $healthy = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $healthy) {
        throw "PostgreSQL did not become healthy"
    }

    # Some CI images restart extension workers immediately after reporting a
    # healthy probe. Retry the actual client connection so this smoke check
    # proves the database is usable, not only that the healthcheck flipped.
    $connected = $false
    $lastClientOutput = @()
    for ($i = 0; $i -lt 15; $i++) {
        $clientOutput = @(docker compose -f $composeFile exec -T $service psql `
            -U postgres -d postgres -v ON_ERROR_STOP=1 `
            -c '\dt' `
            -c 'SELECT version FROM phase2_schema_migrations')
        if ($LASTEXITCODE -eq 0) {
            $clientOutput | Write-Output
            $connected = $true
            break
        }
        $lastClientOutput = $clientOutput
        Start-Sleep -Seconds 1
    }
    if (-not $connected) {
        $lastClientOutput | Write-Output
        throw "PostgreSQL accepted the health probe but not a client connection"
    }
}
finally {
    docker compose -f $composeFile down -v
}
