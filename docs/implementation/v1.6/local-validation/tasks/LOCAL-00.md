# LOCAL-00 — Workspace identity & baseline integrity

Class: `required`

## Required work
- Record git HEAD/status, OS/CPU/RAM, Python/uv/node/pnpm/ffmpeg versions.
- Verify baseline SHA/archive provenance and no Redis/RQ runtime dependency.

## Acceptance gates
- evidence/environment.json
- evidence/git-status.txt

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-00.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-00.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
