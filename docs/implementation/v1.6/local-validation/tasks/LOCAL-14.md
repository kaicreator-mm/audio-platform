# LOCAL-14 — AI Runtime live integration smoke

Class: `external`

## Required work
- Connect to the real AI Runtime deployment using the existing port/boundary.
- Send structured audio.production.plan request and verify returned steps are registry-validated.
- Verify disallowed/invented capability is rejected.

## Acceptance gates
- No provider SDK/model routing added to Audio Platform; operation id/evidence retained.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-14.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-14.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
