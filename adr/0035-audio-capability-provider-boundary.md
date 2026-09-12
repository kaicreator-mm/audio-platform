# ADR-0035 — Audio Capability / Provider boundary

Status: Accepted  
Date: 2026-09-12

## Decision

Domain Harnesses and AudioOperation planners select typed `AudioCapability` ids. Third-party audio
libraries are hidden behind provider adapters in `packages/audio-providers`. Provider imports are lazy,
availability is introspectable, and optional library absence is a normal state.

Capabilities carry provider/version/license metadata. Model-heavy providers require benchmark evidence
before production profile registration. GPL/AGPL/non-commercial constraints are visible metadata and
must never be silently enabled as default dependencies.

## Consequences

- Domain/application code does not import librosa, pyloudnorm, Pedalboard, Torch, Demucs, etc.
- Tests can use deterministic fake capabilities.
- Mature libraries can be upgraded/replaced without changing Harness contracts.
- License and model-maintenance risk remains explicit at the adapter boundary.
