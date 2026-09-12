# LOCAL-09 — Demucs source-separation benchmark

Class: `model`

Depends on: `LOCAL-07`

## Required work
- Pin implementation/checkpoint/hash/license.
- Benchmark vocal-heavy, overlap, mono/stereo, noisy/live and Burmese examples.
- Record runtime/VRAM/RAM/artifacts/downstream impact.

## Acceptance gates
- Promote only with benchmark evidence; otherwise remain REQUIRES_MODEL.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-09.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-09.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
