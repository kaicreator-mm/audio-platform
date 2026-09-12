# v1.6 Status

Date: 2026-09-12

| Phase | Status | Scope |
|---|---|---|
| P0 Standalone & Audio Capability Foundation | DONE | SQLite-first, DB jobs, Redis/RQ removal, Provider Registry, mature-library adapters |
| P1 Professional Execution Core | DONE (foundation) | AudioOperation, typed planner/executor, DecisionPacket, professional workflow contracts |
| P2 Benchmark & Governed Evolution | DONE (foundation) | benchmark contracts/runner, Cairn/dx ports + deterministic fakes, shadow comparison |
| P3 Creative Harness Foundation | DONE (foundation) | creative semantics/alternatives/diversity/replayable plan contracts |
| External/local validation | OPEN | GPU/models, licenses, PostgreSQL/S3, browser, frontend toolchain |

`DONE (foundation)` 表示 PRD v1.6 明确的 foundation exit scope 已实现；不表示专业模型 benchmark、
专家 calibration、完整 creative generation 或所有外部 provider 已 production-certified。

## Current release decision

- Code baseline: READY for local development.
- Default SQLite runtime: READY.
- Optional PostgreSQL/S3: supported by adapter boundary; local evidence required before deployment.
- Heavy ML providers: NOT production-bound until Local Task Pack evidence passes.
- License decisions recorded (run 20260912-2340): Pedalboard (GPL-3.0-only) and Essentia (AGPL-3.0-only) both NOT_ADOPTED; default registry keeps both license-gated (LOCAL-08 / LOCAL-12).
