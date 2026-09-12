"""Side-effect-free shared runtime settings for standalone-first deployments."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class SettingsError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    """Framework-neutral DB/object-store identity.

    SQLite/local files are first-class. PostgreSQL and S3 are independent
    optional adapters. No Redis/RQ setting exists in the runtime contract.
    """

    database_url: str = "sqlite:///./runtime/internal-app.sqlite3"
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    s3_access_key_id: str | None = field(repr=False, default=None)
    s3_secret_access_key: str | None = field(repr=False, default=None)
    s3_addressing_style: str = "path"
    s3_ingestion_bucket: str = "reference-ingestion"
    s3_asset_bucket: str = "audio-assets"
    s3_artifact_bucket: str = "audio-artifacts"
    s3_training_bucket: str = "training-pool"
    log_level: str = "INFO"
    environment: str = "development"

    def __post_init__(self) -> None:
        env = self.environment.lower().strip()
        if env not in {"development", "test", "internal"}:
            raise SettingsError("AUDIO_PLATFORM_ENVIRONMENT must be development, test, or internal")
        object.__setattr__(self, "environment", env)
        parsed = urlsplit(self.database_url)
        if parsed.scheme.startswith("sqlite"):
            pass
        elif parsed.scheme in {"postgresql", "postgresql+psycopg"}:
            if not parsed.hostname or not parsed.path.strip("/"):
                raise SettingsError("PostgreSQL URL must include host and database name")
        else:
            raise SettingsError("database_url must be SQLite or PostgreSQL")
        level = self.log_level.upper().strip()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise SettingsError("invalid log level")
        object.__setattr__(self, "log_level", level)
        if self.s3_endpoint_url is not None:
            endpoint = urlsplit(self.s3_endpoint_url)
            if endpoint.scheme not in {"http", "https"} or not endpoint.netloc:
                raise SettingsError("S3 endpoint must be an absolute http/https URL")
            if not self.s3_access_key_id or not self.s3_secret_access_key:
                raise SettingsError("S3 credentials are required when an endpoint is configured")
            if self.s3_addressing_style != "path":
                raise SettingsError("only path-style S3 addressing is supported")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> RuntimeSettings:
        values = env if env is not None else os.environ

        def opt(name: str, default: str | None = None) -> str | None:
            raw = values.get(name, default)
            return raw.strip() if isinstance(raw, str) and raw.strip() else default

        return cls(
            database_url=opt(
                "AUDIO_PLATFORM_DATABASE_URL", "sqlite:///./runtime/internal-app.sqlite3"
            )
            or "",
            s3_endpoint_url=opt("AUDIO_PLATFORM_S3_ENDPOINT_URL"),
            s3_region=opt("AUDIO_PLATFORM_S3_REGION", "us-east-1") or "us-east-1",
            s3_access_key_id=opt("AUDIO_PLATFORM_S3_ACCESS_KEY_ID"),
            s3_secret_access_key=opt("AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY"),
            s3_addressing_style=opt("AUDIO_PLATFORM_S3_ADDRESSING_STYLE", "path") or "path",
            s3_ingestion_bucket=opt("AUDIO_PLATFORM_S3_INGESTION_BUCKET", "reference-ingestion")
            or "reference-ingestion",
            s3_asset_bucket=opt("AUDIO_PLATFORM_S3_ASSET_BUCKET", "audio-assets") or "audio-assets",
            s3_artifact_bucket=opt("AUDIO_PLATFORM_S3_ARTIFACT_BUCKET", "audio-artifacts")
            or "audio-artifacts",
            s3_training_bucket=opt("AUDIO_PLATFORM_S3_TRAINING_BUCKET", "training-pool")
            or "training-pool",
            log_level=opt("AUDIO_PLATFORM_LOG_LEVEL", "INFO") or "INFO",
            environment=opt("AUDIO_PLATFORM_ENVIRONMENT", "development") or "development",
        )

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def redacted(self) -> dict[str, object]:
        return {
            "database_scheme": urlsplit(self.database_url).scheme,
            "s3_configured": self.s3_endpoint_url is not None,
            "s3_endpoint": (
                f"{urlsplit(self.s3_endpoint_url).scheme}://{urlsplit(self.s3_endpoint_url).netloc}"
                if self.s3_endpoint_url
                else None
            ),
            "environment": self.environment,
            "log_level": self.log_level,
        }


__all__ = ["RuntimeSettings", "SettingsError"]
