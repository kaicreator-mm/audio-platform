# LOCAL-13 — GPU/Torch matrix

Class: `model`

Depends on: `LOCAL-07`

## Required work
- Record CPU plus target CUDA/ROCm/MPS environment.
- Measure model load time, peak VRAM/RAM, determinism/fallback behavior.

## Acceptance gates
- GPU absence never causes silent algorithm substitution.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-13.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-13.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
