<##
.SYNOPSIS
    Load the already-running external v2 Compose credentials into this process.

.DESCRIPTION
    Reads only the external .env file's APP_PASSWORD.  The external Compose
    project uses that value for PostgreSQL, Redis, and SeaweedFS credentials.
    Nothing is written to the external project, and secret values are never
    printed.  Dot-source this script in the same PowerShell session used to
    start the API, worker, migrations, or probes.
#>

param(
    [string]$ExternalEnvPath = 'D:\Data\Docker\citylink\v2\.env',
    [string]$ProjectEnvPath = (Join-Path $PSScriptRoot '..\.env'),
    [string]$S3Endpoint = 'http://127.0.0.1:8333',
    [string]$AllowedOrigin = 'http://127.0.0.1:5173'
)

function Read-EnvFile([string]$Path) {
    $result = @{}
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $result
    }
    Get-Content -LiteralPath $Path | ForEach-Object {
        if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') {
            $result[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
        }
    }
    return $result
}

$projectValues = Read-EnvFile $ProjectEnvPath
$externalValues = Read-EnvFile $ExternalEnvPath
$values = @{}
foreach ($key in $externalValues.Keys) {
    $values[$key] = $externalValues[$key]
}
foreach ($key in $projectValues.Keys) {
    if (-not [string]::IsNullOrWhiteSpace([string]$projectValues[$key])) {
        $values[$key] = $projectValues[$key]
    }
}

$password = [string]$values['APP_PASSWORD']
$databaseUrl = [string]$values['AUDIO_PLATFORM_DATABASE_URL']
$redisUrl = [string]$values['AUDIO_PLATFORM_REDIS_URL']
$accessKey = [string]$values['AUDIO_PLATFORM_S3_ACCESS_KEY_ID']
$secretKey = [string]$values['AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY']
if ([string]::IsNullOrWhiteSpace($databaseUrl) -or [string]::IsNullOrWhiteSpace($redisUrl) -or
    [string]::IsNullOrWhiteSpace($accessKey) -or [string]::IsNullOrWhiteSpace($secretKey)) {
    if ([string]::IsNullOrWhiteSpace($password)) {
        throw 'APP_PASSWORD or complete explicit database/Redis/S3 credentials are required'
    }
    $encodedPassword = [Uri]::EscapeDataString($password)
    if ([string]::IsNullOrWhiteSpace($databaseUrl)) {
        $databaseUrl = "postgresql+psycopg://admin:$encodedPassword@127.0.0.1:5432/citylink"
    }
    if ([string]::IsNullOrWhiteSpace($redisUrl)) {
        $redisUrl = "redis://:$encodedPassword@127.0.0.1:6379/0"
    }
    if ([string]::IsNullOrWhiteSpace($accessKey)) {
        $accessKey = $password
    }
    if ([string]::IsNullOrWhiteSpace($secretKey)) {
        $secretKey = $password
    }
}

# The external PostgreSQL cluster is initialized with SQL_ASCII.  Psycopg
# correctly returns text as bytes for that client encoding, which prevents
# SQLAlchemy/Alembic from parsing the server version.  Pin UTF-8 at the
# application connection boundary; this does not mutate the shared cluster.
if ($databaseUrl -notmatch '(?i)([?&])client_encoding=') {
    $separator = if ($databaseUrl.Contains('?')) { '&' } else { '?' }
    $databaseUrl = "$databaseUrl${separator}client_encoding=utf8"
}

$env:AUDIO_PLATFORM_DATABASE_URL = $databaseUrl
$env:AUDIO_PLATFORM_REDIS_URL = $redisUrl
$env:AUDIO_PLATFORM_S3_ENDPOINT_URL = if ($values['AUDIO_PLATFORM_S3_ENDPOINT_URL']) { $values['AUDIO_PLATFORM_S3_ENDPOINT_URL'] } else { $S3Endpoint }
$env:AUDIO_PLATFORM_S3_REGION = if ($values['AUDIO_PLATFORM_S3_REGION']) { $values['AUDIO_PLATFORM_S3_REGION'] } else { 'us-east-1' }
$env:AUDIO_PLATFORM_S3_ADDRESSING_STYLE = if ($values['AUDIO_PLATFORM_S3_ADDRESSING_STYLE']) { $values['AUDIO_PLATFORM_S3_ADDRESSING_STYLE'] } else { 'path' }
$env:AUDIO_PLATFORM_S3_ACCESS_KEY_ID = $accessKey
$env:AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY = $secretKey
$env:AUDIO_PLATFORM_S3_INGESTION_BUCKET = if ($values['AUDIO_PLATFORM_S3_INGESTION_BUCKET']) { $values['AUDIO_PLATFORM_S3_INGESTION_BUCKET'] } else { 'reference-ingestion' }
$env:AUDIO_PLATFORM_S3_ASSET_BUCKET = if ($values['AUDIO_PLATFORM_S3_ASSET_BUCKET']) { $values['AUDIO_PLATFORM_S3_ASSET_BUCKET'] } else { 'audio-assets' }
$env:AUDIO_PLATFORM_S3_ARTIFACT_BUCKET = if ($values['AUDIO_PLATFORM_S3_ARTIFACT_BUCKET']) { $values['AUDIO_PLATFORM_S3_ARTIFACT_BUCKET'] } else { 'audio-artifacts' }
$env:AUDIO_PLATFORM_S3_TRAINING_BUCKET = if ($values['AUDIO_PLATFORM_S3_TRAINING_BUCKET']) { $values['AUDIO_PLATFORM_S3_TRAINING_BUCKET'] } else { 'training-pool' }
$env:AUDIO_PLATFORM_ALLOWED_ORIGIN = if ($values['AUDIO_PLATFORM_ALLOWED_ORIGIN']) { $values['AUDIO_PLATFORM_ALLOWED_ORIGIN'] } else { $AllowedOrigin }
$env:AUDIO_PLATFORM_ENVIRONMENT = if ($values['AUDIO_PLATFORM_ENVIRONMENT']) { $values['AUDIO_PLATFORM_ENVIRONMENT'] } else { 'development' }
$env:MINIMAX_PROVIDER = if ($values['MINIMAX_PROVIDER']) { $values['MINIMAX_PROVIDER'] } else { 'gmi' }

Write-Output 'External runtime configuration loaded (secrets omitted).'
Write-Output "AUDIO_PLATFORM_DATABASE_URL=postgresql+psycopg://admin:<redacted>@127.0.0.1:5432/citylink"
Write-Output 'AUDIO_PLATFORM_REDIS_URL=redis://:<redacted>@127.0.0.1:6379/0'
Write-Output "AUDIO_PLATFORM_S3_ENDPOINT_URL=$($env:AUDIO_PLATFORM_S3_ENDPOINT_URL)"
Write-Output 'AUDIO_PLATFORM_S3_ACCESS_KEY_ID=<redacted>'
Write-Output 'AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY=<redacted>'
Write-Output 'AUDIO_PLATFORM_S3_ASSET_BUCKET=audio-assets'
Write-Output 'MINIMAX_PROVIDER=gmi'
