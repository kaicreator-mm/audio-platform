from pathlib import Path

import pytest
from audio_platform_ops_api.settings import Settings
from pydantic import SecretStr, ValidationError

TOKEN = "development-token-" + "x" * 20


def test_development_settings_keep_secrets_out_of_repr():
    settings = Settings(dev_token=SecretStr(TOKEN)).prepare()
    assert settings.environment == "development"
    assert TOKEN not in repr(settings)
    assert settings.public()["s3_configured"] is False
    assert settings.public()["database"] == "sqlite"


def test_environment_is_bounded():
    with pytest.raises(ValidationError):
        Settings(environment="staging")


def test_internal_settings_allow_standalone_sqlite(tmp_path: Path):
    token_file = tmp_path / "operator-token-hashes.json"
    token_file.write_text("{}", encoding="utf-8")
    settings = Settings(
        environment="internal",
        database_url="sqlite:///./runtime/internal.sqlite3",
        operator_token_hashes_file=token_file,
    ).prepare()
    assert settings.is_sqlite is True
    assert settings.public()["environment"] == "internal"
    assert settings.public()["s3_configured"] is False


def test_internal_settings_allow_optional_postgres_and_s3(tmp_path: Path):
    token_file = tmp_path / "operator-token-hashes.json"
    token_file.write_text("{}", encoding="utf-8")
    settings = Settings(
        environment="internal",
        database_url="postgresql+psycopg://operator:password@db.example/audio",
        s3_endpoint_url="https://objects.example",
        s3_access_key_id=SecretStr("access-key"),
        s3_secret_access_key=SecretStr("secret-key"),
        operator_token_hashes_file=token_file,
    ).prepare()
    assert settings.is_sqlite is False
    assert settings.public()["s3_configured"] is True


def test_internal_settings_reject_development_token(tmp_path: Path):
    token_file = tmp_path / "operator-token-hashes.json"
    token_file.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="DEV_TOKEN"):
        Settings(
            environment="internal",
            operator_token_hashes_file=token_file,
            dev_token=SecretStr(TOKEN),
        ).prepare()


def test_internal_settings_require_token_hash_file():
    with pytest.raises(ValueError, match="OPERATOR_TOKEN_HASHES_FILE"):
        Settings(environment="internal").prepare()
