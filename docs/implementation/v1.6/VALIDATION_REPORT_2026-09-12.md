# v1.6 Workspace Validation — 2026-09-12

## Passed

- Harness focused/full group: 513 passed, 6 skipped.
- Internal app group: 165 passed, 10 skipped.
- E2E group: 5 passed, 1 skipped.
- Remaining root/core tests: 295 passed.
- Python compileall across packages/verticals/apps/tools/scripts: PASS.
- OpenAPI checked-in snapshot: regenerated and drift check PASS.
- Architecture audit: PASS, with source-package root commit fallback when historical SHA is unavailable.
- SQLite Alembic empty DB -> HEAD: PASS (`0021_standalone_job_runtime`).
- `uv lock --check`: PASS.

**Unique Python total: 978 passed, 17 skipped, 0 failed (995 collected).**

No observed code-test failure remains in the executable Python test surface.

## Not executed in this container

- Ruff / Pyright: executables not installed in current container.
- pnpm frontend tests/build: pnpm not installed and network unavailable.
- PostgreSQL integration: opt-in database URL not configured.
- Playwright browser smoke: browser dependency not installed.
- GPU/model-heavy benchmark: no approved checkpoint/evidence profile.

These are OPEN evidence tasks, not failures; see `LOCAL_TASK_PACK.md`.
