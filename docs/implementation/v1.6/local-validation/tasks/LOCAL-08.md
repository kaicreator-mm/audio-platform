# LOCAL-08 — Pedalboard license decision

Class: `decision`

Depends on: `LOCAL-07`

## Required work
- Record ACCEPT or NOT_ADOPTED for GPLv3 implications.
- If accepted, pin version and run provider tests with license_accepted=True.

## Acceptance gates
- Decision is explicit; default registry never enables it accidentally.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-08.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-08.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
