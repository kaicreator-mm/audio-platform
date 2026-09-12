# LOCAL-02 — Frontend toolchain

Class: `required`

Depends on: `LOCAL-01`

## Required work
- pnpm install --frozen-lockfile
- pnpm test:run
- pnpm build
- pnpm api:check

## Acceptance gates
- Vitest/build/generated API drift all pass.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-02.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-02.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
