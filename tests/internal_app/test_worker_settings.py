"""Worker settings for the standalone-first runtime."""

from __future__ import annotations

from pathlib import Path

import pytest
from adapters.runtime import RuntimeSettings
from audio_platform_ops_api.settings import Settings
from audio_platform_worker.config import WorkerSettings
from pydantic import SecretStr

OPTIONAL_ENV = {
    "AUDIO_PLATFORM_ENVIRONMENT": "internal",
    "AUDIO_PLATFORM_DATABASE_URL": "postgresql+psycopg://operator:pw@db.internal/audio",
    "AUDIO_PLATFORM_S3_ENDPOINT_URL": "https://objects.internal",
    "AUDIO_PLATFORM_S3_REGION": "us-east-1",
    "AUDIO_PLATFORM_S3_ACCESS_KEY_ID": "access-key",
    "AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY": "secret-key",
    "AUDIO_PLATFORM_S3_ADDRESSING_STYLE": "path",
    "AUDIO_PLATFORM_S3_INGESTION_BUCKET": "ingest-pool",
    "AUDIO_PLATFORM_S3_ASSET_BUCKET": "assets-pool",
    "AUDIO_PLATFORM_S3_ARTIFACT_BUCKET": "artifact-pool",
    "AUDIO_PLATFORM_S3_TRAINING_BUCKET": "training-pool",
}


def test_worker_and_api_share_optional_backend_identity(tmp_path: Path) -> None:
    token_file = tmp_path / "operator-token-hashes.json"
    token_file.write_text("{}", encoding="utf-8")
    worker = WorkerSettings.from_env(OPTIONAL_ENV)
    runtime = RuntimeSettings.from_env(OPTIONAL_ENV)
    api = Settings(
        environment="internal",
        database_url=runtime.database_url,
        s3_endpoint_url=runtime.s3_endpoint_url,
        s3_region=runtime.s3_region,
        s3_access_key_id=SecretStr(runtime.s3_access_key_id or ""),
        s3_secret_access_key=SecretStr(runtime.s3_secret_access_key or ""),
        s3_addressing_style=runtime.s3_addressing_style,
        s3_ingestion_bucket=runtime.s3_ingestion_bucket,
        s3_asset_bucket=runtime.s3_asset_bucket,
        s3_artifact_bucket=runtime.s3_artifact_bucket,
        s3_training_bucket=runtime.s3_training_bucket,
        operator_token_hashes_file=token_file,
    ).prepare()
    assert worker.database_url == runtime.database_url == api.database_url
    assert worker.s3_endpoint_url == runtime.s3_endpoint_url == api.s3_endpoint_url


def test_internal_worker_accepts_sqlite_and_local_files() -> None:
    settings = WorkerSettings.from_env({"AUDIO_PLATFORM_ENVIRONMENT": "internal"})
    assert settings.environment == "internal"
    assert settings.database_url.startswith("sqlite")
    assert settings.s3_endpoint_url is None


def test_s3_is_optional_but_requires_credentials_when_configured() -> None:
    with pytest.raises(ValueError, match="S3 credentials"):
        WorkerSettings.from_env({"AUDIO_PLATFORM_S3_ENDPOINT_URL": "https://objects.internal"})


def test_development_worker_keeps_local_defaults() -> None:
    settings = WorkerSettings.from_env({})
    assert settings.environment == "development"
    assert settings.database_url.startswith("sqlite")
    assert settings.s3_endpoint_url is None
    assert settings.poll_interval_seconds > 0
    assert settings.batch_size > 0


def test_worker_poll_configuration_is_bounded() -> None:
    with pytest.raises(ValueError, match="positive"):
        WorkerSettings.from_env({"AUDIO_PLATFORM_WORKER_POLL_SECONDS": "0"})
    with pytest.raises(ValueError, match="positive"):
        WorkerSettings.from_env({"AUDIO_PLATFORM_WORKER_BATCH_SIZE": "0"})


def test_redacted_runtime_identity_contains_no_secrets() -> None:
    runtime = RuntimeSettings.from_env(OPTIONAL_ENV)
    redacted = runtime.redacted()
    joined = repr(redacted)
    assert "access-key" not in joined
    assert "secret-key" not in joined
    assert "pw@" not in joined
    assert redacted["s3_configured"] is True
    assert redacted["environment"] == "internal"
