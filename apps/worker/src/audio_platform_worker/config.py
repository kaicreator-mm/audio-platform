"""Standalone-first worker configuration."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from adapters.runtime import RuntimeSettings

_DEFAULT_DATABASE_URL = "sqlite:///./runtime/internal-app.sqlite3"
_DEFAULT_MUSIC_ROOT = "D:/Music/MM"
_DEFAULT_DATA_DIR = "runtime/internal-app"
_DEFAULT_HARNESS_REPLAY_REPORT_DIR = "eval/harness/reports"


@dataclass(frozen=True, slots=True)
class WorkerSettings:
    database_url: str = _DEFAULT_DATABASE_URL
    music_root: Path = Path(_DEFAULT_MUSIC_ROOT)
    data_dir: Path = Path(_DEFAULT_DATA_DIR)
    environment: str = "development"
    poll_interval_seconds: float = 0.5
    batch_size: int = 8
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    s3_access_key_id: str | None = field(default=None, repr=False)
    s3_secret_access_key: str | None = field(default=None, repr=False)
    s3_addressing_style: str = "path"
    s3_ingestion_bucket: str = "reference-ingestion"
    s3_asset_bucket: str = "audio-assets"
    s3_artifact_bucket: str = "audio-artifacts"
    s3_training_bucket: str = "training-pool"
    harness_replay_report_dir: Path = Path(_DEFAULT_HARNESS_REPLAY_REPORT_DIR)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> WorkerSettings:
        values = env if env is not None else os.environ
        runtime = RuntimeSettings.from_env(values)

        def get(name: str, default: str) -> str:
            raw = values.get(name, default)
            return raw.strip() if isinstance(raw, str) else default

        settings = cls(
            database_url=runtime.database_url,
            music_root=Path(get("AUDIO_PLATFORM_MUSIC_ROOT", _DEFAULT_MUSIC_ROOT))
            .expanduser()
            .resolve(),
            data_dir=Path(get("AUDIO_PLATFORM_DATA_DIR", _DEFAULT_DATA_DIR)).expanduser().resolve(),
            environment=runtime.environment,
            poll_interval_seconds=float(get("AUDIO_PLATFORM_WORKER_POLL_SECONDS", "0.5")),
            batch_size=int(get("AUDIO_PLATFORM_WORKER_BATCH_SIZE", "8")),
            s3_endpoint_url=runtime.s3_endpoint_url,
            s3_region=runtime.s3_region,
            s3_access_key_id=runtime.s3_access_key_id,
            s3_secret_access_key=runtime.s3_secret_access_key,
            s3_addressing_style=runtime.s3_addressing_style,
            s3_ingestion_bucket=runtime.s3_ingestion_bucket,
            s3_asset_bucket=runtime.s3_asset_bucket,
            s3_artifact_bucket=runtime.s3_artifact_bucket,
            s3_training_bucket=runtime.s3_training_bucket,
            harness_replay_report_dir=Path(
                get("AUDIO_PLATFORM_HARNESS_REPLAY_REPORT_DIR", _DEFAULT_HARNESS_REPLAY_REPORT_DIR)
            )
            .expanduser()
            .resolve(),
        )
        if settings.poll_interval_seconds <= 0 or settings.batch_size <= 0:
            raise ValueError("worker poll interval and batch size must be positive")
        return settings


__all__ = ["WorkerSettings"]
