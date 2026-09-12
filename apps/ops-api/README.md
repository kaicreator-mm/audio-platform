# Internal Operations API

Main authenticated FastAPI surface for Ops Web.

Current OpenAPI snapshot contains 59 paths / 64 operations across assets, songs, versions, analysis, jobs,
operations, eval/evidence, generation, QC, performer and system operations.

v1.5 will extend this surface only after Harness/Form/AudioOperation contracts are frozen.

```bash
uv run alembic -c alembic.ini upgrade head
uv run uvicorn audio_platform_ops_api.app:create_app --factory --host 127.0.0.1 --port 8000
uv run python scripts/check_ops_openapi.py
```

See `../../docs/operations/CONFIGURATION.md`.
