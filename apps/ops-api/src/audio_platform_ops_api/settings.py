"""Runtime configuration for the repository-owned internal app processes."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class Settings(BaseSettings):
    """Environment-backed settings with a safe SQLite development profile.

    Durable deployments set the documented `AUDIO_PLATFORM_*` variables to
    SQLite/local files are the complete standalone default. PostgreSQL and S3 are optional adapters.
    """

    model_config = SettingsConfigDict(env_prefix="AUDIO_PLATFORM_", extra="ignore")

    database_url: str = "sqlite:///./runtime/internal-app.sqlite3"
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_addressing_style: Literal["path"] = "path"
    s3_ingestion_bucket: str = "reference-ingestion"
    s3_asset_bucket: str = "audio-assets"
    s3_artifact_bucket: str = "audio-artifacts"
    s3_training_bucket: str = "training-pool"
    allowed_origin: str = "http://127.0.0.1:5173"
    log_level: str = "INFO"
    environment: str = "development"
    data_dir: Path = Path("runtime/internal-app")
    music_root: Path = Path("D:/Music/MM")
    web_dist_dir: Path | None = None
    operator_token_hashes_file: Path | None = None
    dev_token: SecretStr | None = None
    human_gates_enabled: bool = False
    probe_external_services: bool = False
    service_version: str = "1.0.0"

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in {"development", "test", "internal"}:
            raise ValueError("environment must be development, test, or internal")
        return normalized

    @field_validator("s3_region")
    @classmethod
    def validate_s3_region(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or any(ord(char) < 33 or ord(char) > 126 for char in normalized):
            raise ValueError("s3_region must contain visible ASCII")
        return normalized

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.upper().strip()
        if normalized not in _LOG_LEVELS:
            raise ValueError("log_level must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        return normalized

    @field_validator("allowed_origin")
    @classmethod
    def validate_allowed_origin(cls, value: str) -> str:
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.netloc == "*"
        ):
            raise ValueError("allowed_origin must be one absolute origin URL")
        return value.strip()

    def prepare(self) -> Settings:
        self.data_dir = self.data_dir.resolve()
        self.music_root = self.music_root.expanduser().resolve()
        if self.web_dist_dir is not None:
            self.web_dist_dir = self.web_dist_dir.expanduser().resolve()
        self.log_level = self.log_level.upper()
        self.environment = self.environment.lower()
        if self.environment == "internal":
            self._validate_internal()
        return self

    def _validate_internal(self) -> None:
        # Internal is an access/security posture, not an infrastructure bundle.
        from adapters.runtime import RuntimeSettings, SettingsError

        try:
            RuntimeSettings(
                database_url=self.database_url,
                s3_endpoint_url=self.s3_endpoint_url,
                s3_region=self.s3_region,
                s3_access_key_id=(
                    self.s3_access_key_id.get_secret_value() if self.s3_access_key_id else None
                ),
                s3_secret_access_key=(
                    self.s3_secret_access_key.get_secret_value()
                    if self.s3_secret_access_key
                    else None
                ),
                s3_addressing_style=self.s3_addressing_style,
                s3_ingestion_bucket=self.s3_ingestion_bucket,
                s3_asset_bucket=self.s3_asset_bucket,
                s3_artifact_bucket=self.s3_artifact_bucket,
                s3_training_bucket=self.s3_training_bucket,
                log_level=self.log_level,
                environment=self.environment,
            )
        except SettingsError as exc:
            raise ValueError(str(exc)) from exc
        if self.dev_token is not None:
            raise ValueError("AUDIO_PLATFORM_DEV_TOKEN is not allowed in internal")
        if self.operator_token_hashes_file is None or not self.operator_token_hashes_file.is_file():
            raise ValueError(
                "AUDIO_PLATFORM_OPERATOR_TOKEN_HASHES_FILE must name an existing file for internal"
            )

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def public(self) -> dict[str, Any]:
        return {
            "environment": self.environment,
            "database": "sqlite" if self.is_sqlite else "postgresql",
            "source_root": str(self.music_root),
            "external_probe": self.probe_external_services,
            "human_gates_enabled": self.human_gates_enabled,
            "s3_configured": self.s3_endpoint_url is not None,
        }


def load_settings() -> Settings:
    return Settings().prepare()
