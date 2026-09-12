# LOCAL-01 — Locked dependencies + static verification

Class: `required`

Depends on: `LOCAL-00`

## Required work
- uv sync --locked --group dev
- uv lock --check
- ruff check .
- ruff format --check .
- pyright packages verticals tools apps
- pytest -q

## Acceptance gates
- All commands exit 0.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-01.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-01.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
