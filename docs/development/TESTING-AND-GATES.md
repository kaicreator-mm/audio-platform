# Testing and Gates — v1.6

## Default developer gate

```bash
uv sync --locked --group dev
uv run ruff check .
uv run ruff format --check .
uv run pyright packages verticals tools apps
uv run pytest -q
python -m alembic -c alembic.ini upgrade head
```

Frontend:

```bash
pnpm --dir apps/ops-web install --frozen-lockfile
pnpm --dir apps/ops-web test:run
pnpm --dir apps/ops-web build
```

## Optional gates

- PostgreSQL: only when a throwaway test DB URL is explicitly supplied.
- S3-compatible store: only when disposable credentials/endpoint are supplied.
- Playwright: optional production-bundle browser smoke, not default unit/integration testing.
- ML provider benchmarks: require pinned model/checkpoint/license evidence.

A missing optional environment must SKIP/NOT-RUN, never masquerade as PASS.
