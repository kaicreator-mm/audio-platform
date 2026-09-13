# v1.6 Status

Date: 2026-09-12

| Phase | Status | Scope |
|---|---|---|
| P0 Standalone & Audio Capability Foundation | DONE | SQLite-first, DB jobs, Redis/RQ removal, Provider Registry, mature-library adapters |
| P1 Professional Execution Core | DONE (foundation) | AudioOperation, typed planner/executor, DecisionPacket, professional workflow contracts |
| P2 Benchmark & Governed Evolution | DONE (foundation) | benchmark contracts/runner, Cairn/dx ports + deterministic fakes, shadow comparison |
| P3 Creative Harness Foundation | DONE (foundation) | creative semantics/alternatives/diversity/replayable plan contracts |
| External/local validation | CLOSED (run 20260912-2340) | LOCAL-00..16 executed; outcomes below |
| Hidden validation (Phase 3) | PASS (run 20260912-2340) | Pack runner verdict verbatim: `"result": "PASS"` — pytest 22 passed / 0 skipped, `HV-MIG-001 PASS`; run 2 executed against the frozen pre-fix HEAD `776e689372c88ec4ff6251893c74a0d9f354c3cf`; post-freeze re-runs all PASS: run 3 at fix commit `40730c7`, run 4 at `c1945d7` (after the noisereduce + F-LOCAL-04-1 fixes) |

`DONE (foundation)` 表示 PRD v1.6 明确的 foundation exit scope 已实现；不表示专业模型 benchmark、
专家 calibration、完整 creative generation 或所有外部 provider 已 production-certified。

## Current release decision

- Code baseline: READY for local development.
- Default SQLite runtime: READY.
- Optional PostgreSQL/S3: supported by adapter boundary; local evidence required before deployment.
- Heavy ML providers: NOT production-bound until Local Task Pack evidence passes.
- License decisions recorded (run 20260912-2340): Pedalboard (GPL-3.0-only) and Essentia (AGPL-3.0-only) both NOT_ADOPTED; default registry keeps both license-gated (LOCAL-08 / LOCAL-12).

## Local validation closeout (run 20260912-2340)

| Task | Verdict | Note |
|---|---|---|
| LOCAL-00..07, 09, 10, 13, 14 | PASS | identity/baseline, locked deps + static gates, frontend toolchain, SQLite release profile, PG optional backend, S3 optional backend, Playwright smoke, scientific clean-room, Demucs / singing-F0 / torch-matrix benchmarks, AI Runtime live smoke |
| LOCAL-08 / LOCAL-12 | PASS — decision NOT_ADOPTED | Pedalboard GPL-3.0-only; Essentia AGPL-3.0-only (+ no Windows wheels); registries stay fail-closed |
| LOCAL-11 | PASS_WITH_BLOCKED_PROVIDER | allin1 uninstallable on Windows (natten/madmom chain); librosa model-free reference PASS; `music.structure.allin1` stays MISSING_DEPENDENCY |
| LOCAL-15 | BLOCKED_ON_HUMAN_EVAL | automated calibration complete (real licensed corpus, 13 runs, 0 invalid/0 unnecessary); engineer/musician listening scorecard PENDING — not claimable autonomously |
| LOCAL-16 | PASS | all 11 closeout gates exit 0 (see below) |

Known gaps, honestly recorded: GPU (CUDA/ROCm/MPS) axes unmeasured — no hardware present (LOCAL-13); demucs/torchcrepe/basic-pitch capabilities stay `requires_model` — no promotion on synthetic fixtures (LOCAL-09/10); F-LOCAL-04-1 (PG idempotent re-create divergence) FIXED post-freeze at `c1945d7`; LOCAL-07 noisereduce findings (silence NaN artifact, 2D allocation bomb) FIXED post-freeze at `79d29da`.

LOCAL-16 closeout gates (all exit 0): `uv lock --check`; `uv sync --locked --group dev`; `ruff check .`; `ruff format --check .`; `pyright packages verticals tools apps` (0 errors); full pytest 969 passed / 0 failed / 27 skipped; `pnpm install --frozen-lockfile`; vitest 63/63; `build`; `api:check`; fresh-SQLite `alembic upgrade head` to `0021_standalone_job_runtime`. Evidence archive: `runtime/v1.6-local-evidence/audio-platform-v1.6.0-local-evidence-20260912-2340.tar.xz` (sha256 in EVIDENCE-INDEX.md). Final closeout HEAD: recorded post-commit below.

Closeout content commit: `1bd7a08a822a2cb0fc07c02c5a383e086a7c88a0` (LOCAL-16 verdict, docs sync, evidence-index hashes). Packaged baseline commit (the validated-baseline archives in the run's deliverables dir are built from this tree): `95a5492534805afbd6ecbc227db7957dff5ffab2` — post-freeze fix `40730c7` plus docs-only commits; the branch HEAD is the follow-up docs commit recording this line (self-reference prevents embedding its own SHA); verify with `git log -1 --oneline`.

Final validation report for this run: `docs/implementation/v1.6/VALIDATION_REPORT-20260912-2340.md`
(run identity, LOCAL-00..16 verdicts, Hidden Validation PASS run 2, final gate numbers — post-hidden
pytest 973 passed / 0 failed / 23 skipped, frontend quartet re-verified exit 0 — adoption state,
unresolved risks; "VALIDATED" label withheld pending LOCAL-15 human sign-off). Final regression
touch-up evidence: `runtime/v1.6-local-evidence/20260912-2340/FINAL-REGRESSION/` (indexed in
EVIDENCE-INDEX.md).

Post-freeze fix (LOCAL-07 truncation fail-open): provider read paths now fail closed with
`AudioTruncationError` on truncated WAV/AIFF/Ogg containers and short MP3/FLAC decodes; valid
WAV/FLAC/MP3/OGG loading preserved (measured anti-false-positive guard). See "Post-freeze change —
truncation fail-closed (LOCAL-07 finding)" in `VALIDATION_REPORT-20260912-2340.md`; evidence in
`runtime/v1.6-local-evidence/20260912-2340/POSTFREEZE-TRUNCATION/` (pytest 991/0/29, Hidden
Validation run 3 PASS at fix commit `40730c7`).

Post-freeze fix 2 (LOCAL-07 noisereduce findings, commit `79d29da`): `audio.repair.spectral_gate`
validates the reduced signal is finite BEFORE writing any artifact (pure silence previously
produced a full-scale NaN-derived PCM file as success — now typed `AudioNonFiniteError`, no file),
and multichannel input is dispatched per-channel (noisereduce's 2D path previously attempted
98.6 GiB / 1.16 TiB allocations on 5 s / 60 s stereo; now 0.39 s / 68.6 MiB and 4.84 s / 201.9 MiB,
bit-identical output to the 1D path). Evidence:
`runtime/v1.6-local-evidence/20260912-2340/POSTFREEZE-NOISEREDUCE/`.

Post-freeze fix 3 (F-LOCAL-04-1, commit `c1945d7`): idempotent re-create fallback in
`create_qc_result` / `create_performer_task` / `create_performance_order` now performs the
fallback lookup on a fresh connection, so a failed INSERT no longer poisons it on PostgreSQL
(previously `InFailedSqlTransaction`; SQLite hid the bug via statement-level rollback). Facade
public surface unchanged (architecture audit PASS); PG integration suite 12/12. Evidence:
`runtime/v1.6-local-evidence/20260912-2340/F-LOCAL-04-1/`.

Post-fix consolidated validation (all commits through `c1945d7`): full pytest with optional stack
999 passed / 0 failed / 36 skipped; locked-venv state 978 passed / 0 failed / 57 skipped;
ruff/format/pyright clean; Hidden Validation run 4 PASS (`pytest_exit: 0, migration_exit: 0`,
22 passed / 0 skipped) at `c1945d7` — log `runs/run4-postfreeze2.log` in the hidden-validation
runs dir, artifacts `run4-*` under `HIDDEN-VALIDATION/`.
