# LOCAL-06 — Playwright optional browser smoke

Class: `optional`

Depends on: `LOCAL-01`

## Required work
- Install browser group + Chromium.
- Build production frontend.
- Run one minimal real-browser release smoke.

## Acceptance gates
- Production bundle + FastAPI + Chromium smoke passes; no large browser suite required.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-06.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-06.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
