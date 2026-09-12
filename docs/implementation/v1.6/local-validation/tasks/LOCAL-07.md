# LOCAL-07 — Scientific audio provider clean-room

Class: `required`

## Required work
- In a clean venv install/pin numpy, scipy, soundfile, librosa, pyloudnorm, soxr, noisereduce.
- Run audio capability tests on mono/stereo/silence/short/long/clipped/noisy fixtures.
- Record versions/licenses and fixture hashes.

## Acceptance gates
- No silent fallback; numerical outputs are finite or explicitly unknown at defined boundaries.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-07.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-07.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
