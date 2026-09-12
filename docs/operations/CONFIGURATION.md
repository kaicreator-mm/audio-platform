# Configuration — v1.6

## Standard runtime

Defaults are local and self-contained:

- database: SQLite (`AUDIO_PLATFORM_DATABASE_URL` may override);
- media/object storage: local `data_dir`;
- jobs: database-backed local executor / DB worker;
- no Redis/RQ settings exist.

## Optional database

Set `AUDIO_PLATFORM_DATABASE_URL` to a PostgreSQL SQLAlchemy URL only when a PostgreSQL deployment is desired.
The application contract must remain the same as SQLite; PostgreSQL is a scale/concurrency adapter, not a different product mode.

## Optional object storage

S3-compatible storage is enabled only when an endpoint plus credentials are configured. If not configured, local filesystem remains authoritative.

## Optional browser validation

Playwright belongs to the `browser` dependency group and is only required for real-browser release smoke.

## Secrets

Never commit tokens, DB credentials, S3 credentials, model download credentials or provider secrets.
