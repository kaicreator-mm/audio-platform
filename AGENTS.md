# Agent repository map

Keep this file short. It is a map, not the product manual.

## Current milestone

Current development baseline: **v1.6.0 Standalone Audio Capability Baseline**.
P0–P3 foundation scope defined by the v1.6 PRD is implemented in source. Heavy model/provider calibration and
system-specific evidence remain explicit local tasks and must not be reported as passed without evidence.

## Mandatory reading order

1. `README.md`
2. `ARCHITECTURE.md`
3. `docs/README.md`
4. `docs/CURRENT_STATE.md`
5. `docs/product/PRD-v1.6.0.md`
6. `docs/implementation/v1.6/STATUS.md`
7. `docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md`
8. exact task / local validation task
9. nearest nested `AGENTS.md`
10. relevant `adr/`

## Hard boundaries

- SQLite + local files + DB-backed jobs are the standard runtime.
- PostgreSQL/S3/Playwright/ML stacks are optional adapters or validation profiles.
- Do not reintroduce Redis/RQ.
- `audio-harness` stays framework-neutral.
- `audio-production` never imports third-party DSP/ML libraries directly.
- Third-party libraries are reached through `audio-kernel` capability contracts / `audio-providers`.
- Unknown capability IDs fail closed.
- Destructive/high-risk actions require explicit approval semantics.
- Generic model routing belongs to AI Runtime.
- Cairn/dx-service cannot directly mutate ACTIVE Harness.
- Never fabricate benchmarks, native-speaker ratings, licenses, model terms, rights/consent or calibration evidence.

## Task protocol

Tests -> Contract/Interface -> Implementation -> Failure Handling -> Docs -> Validation.

## v1.6 validation workflow

For v1.6 work, use `docs/implementation/v1.6/local-validation/TASK_DAG.md` as the authoritative
local-completion order. Complete LOCAL-00 through LOCAL-16 before opening any external Hidden
Validation Pack. Hidden tests, fixtures, thresholds, and expected outputs must never be copied into
the repository or inspected during implementation.
