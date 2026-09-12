# LOCAL-05 — S3-compatible optional backend

Class: `optional`

Depends on: `LOCAL-01`

## Required work
- Use disposable MinIO/S3/SeaweedFS endpoint.
- Run object-store integration and cleanup.

## Acceptance gates
- Default local-files path remains independent; S3 path passes when configured.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-05.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-05.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
