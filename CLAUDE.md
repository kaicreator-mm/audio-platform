# Claude Code entrypoint

Use the same repository truth as every other Coding Agent; do not maintain a separate Claude-only architecture or tool manual.

Read, in order:

1. `AGENTS.md`
2. `ARCHITECTURE.md`
3. `docs/CURRENT_STATE.md`
4. `docs/product/PRD-v1.6.0.md`
5. `docs/implementation/v1.6/STATUS.md`
6. `docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md`
7. the exact task / local validation task
8. nearest nested `AGENTS.md`
9. relevant ADRs

Do not reintroduce Redis/RQ or make PostgreSQL/S3/browser/ML stacks mandatory for the standard runtime.
Do not guess Cairn, dx-service or AI Runtime external contracts. When a real contract is absent, preserve Port/Fake/contract-test boundaries.
Do not fabricate provider benchmark, license, model, rights or expert-calibration evidence.

## v1.6 validation workflow

For v1.6 work, use `docs/implementation/v1.6/local-validation/TASK_DAG.md` as the authoritative
local-completion order. Complete LOCAL-00 through LOCAL-16 before opening any external Hidden
Validation Pack. Hidden tests, fixtures, thresholds, and expected outputs must never be copied into
the repository or inspected during implementation.
