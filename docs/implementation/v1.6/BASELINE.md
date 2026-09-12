# v1.6 Local Development Baseline

Date: 2026-09-12
Baseline type: source/worktree development baseline

## Product baseline

- PRD: `docs/product/PRD-v1.6.0.md`
- Runtime: SQLite + local filesystem + DB-backed jobs
- Optional: PostgreSQL, S3, Playwright, scientific/ML provider stacks
- Removed from current runtime: Redis/RQ
- Latest migration: `0021_standalone_job_runtime`

## Implemented phase scope

- P0: DONE
- P1: DONE (foundation)
- P2: DONE (foundation)
- P3: DONE (foundation)

See `STATUS.md` for precise semantics. Heavy provider certification and external infrastructure evidence remain in `LOCAL_TASK_PACK.md`.

## Workspace validation

- Python unique total: 978 passed / 17 skipped / 0 failed.
- SQLite fresh Alembic chain to HEAD: PASS.
- OpenAPI snapshot + frontend generated client drift: PASS.
- Architecture audit: PASS.
- `uv lock --check`: PASS.
- compileall: PASS.

Ruff/Pyright/pnpm build/optional PostgreSQL/Playwright/model benchmarks are intentionally local evidence tasks because this container lacks their installed toolchain or external environment.
