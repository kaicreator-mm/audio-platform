# LOCAL-10 — Singing F0 benchmark

Class: `model`

Depends on: `LOCAL-07`

## Required work
- Compare pYIN, TorchCREPE and Basic Pitch where applicable.
- Include vibrato, breathy voice, polyphonic bleed, octave errors and Burmese singing.

## Acceptance gates
- Report voiced/unvoiced, octave error, median cents error and latency; choose provider only with evidence.

## Required evidence
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-10.json`
- `runtime/v1.6-local-evidence/<run-id>/LOCAL-10.log`
- Include command, exit code, environment identity, and artifact/model hashes where applicable.
