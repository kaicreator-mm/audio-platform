# v1.6.0 Final Validation Report

Run id: `20260912-2340` · Status: **engineering validation PASS + Hidden Validation PASS** ·
Final "VALIDATED" baseline label: **withheld pending LOCAL-15 human sign-off** (see Unresolved risks).

## 1. Run identity

| Field | Value |
| --- | --- |
| Run id | `20260912-2340` (opened 2026-09-12 23:40 UTC+8; closed 2026-09-13 UTC+8) |
| Branch | `v1.6-local-validation` |
| Hidden Validation frozen HEAD | `776e689372c88ec4ff6251893c74a0d9f354c3cf` (pack executed against this exact tree) |
| Pre-closeout HEAD (final regression) | `a303048c8a9753b8915031643b50956dbe461294` |
| Final HEAD | the commit that introduces this report (self-reference prevents embedding its own SHA; parent is `a303048`; confirm with `git log -1 --oneline`) |
| Machine | Windows 11 Pro (10.0.26200, x64), AMD Ryzen 7 7840HS 8C/16T, 55.19 GB RAM, no NVIDIA/ROCm/MPS GPU |
| Evidence root | `runtime/v1.6-local-evidence/20260912-2340/` (untracked; hashes in `docs/implementation/v1.6/local-validation/EVIDENCE-INDEX.md`) |
| Evidence archives | `audio-platform-v1.6.0-local-evidence-20260912-2340.tar.xz`, `audio-platform-v1.6-hidden-validation-20260913-052704.tar.gz` |

## 2. Per-task verdicts (LOCAL-00 .. LOCAL-16)

| Task | Verdict | One-line outcome | Evidence |
| --- | --- | --- | --- |
| LOCAL-00 | PASS | Workspace identity + baseline integrity recorded (HEAD, git status, OS/CPU/RAM/GPU). | `LOCAL-00.json` |
| LOCAL-01 | PASS | Locked deps (`uv lock --check`, `uv sync --locked`) + ruff check/format, pyright, pytest gates exit 0; first-run BLOCKED state fixed with recorded fixes. | `LOCAL-01-FIX.json` |
| LOCAL-02 | PASS | Frontend toolchain quartet exit 0 (install, vitest 63/63, build, api:check); one timing flake fixed mechanically in test setup. | `LOCAL-02.json` |
| LOCAL-03 | PASS | SQLite release profile: fresh DB to alembic head `0021_standalone_job_runtime` (28 tables), 14/14 live scenario steps (crash->reconcile->retry, claim race 1 winner, CAS, restart recovery), uvicorn 200s with zero PG/Redis/S3. | `LOCAL-03.json` |
| LOCAL-04 | PASS | PostgreSQL optional backend on shared `postgres-18`: integration 10/10, cross-module parity 27/27, SQLite-default independence (16 skipped with no env); finding F-LOCAL-04-1 recorded. | `LOCAL-04.json` |
| LOCAL-05 | PASS | S3 optional backend (SeaweedFS, boto3 s3v4 path-style): 14/14 checks — round-trips hash-verified, wrong-secret fail-closed, unreachable endpoint writes zero local files. | `LOCAL-05.json` |
| LOCAL-06 | PASS | Playwright optional browser smoke: 12 passed / 1 not_configured (PG-only schema_signature) / 0 failed; optionality proven both directions (no browser group still exit 0). | `LOCAL-06.json` |
| LOCAL-07 | PASS (fail-open findings recorded) | Scientific clean-room adopters pinned (numpy/scipy/soundfile/librosa/pyloudnorm/soxr); findings: truncated-WAV partial reads, noisereduce NaN-on-silence / huge 2D allocations. | `LOCAL-07.json` |
| LOCAL-08 | PASS — NOT_ADOPTED | Pedalboard 0.9.25 verified GPL-3.0-only from PyPI + upstream; default registry stays license-gated fail-closed. | `LOCAL-08.json` |
| LOCAL-09 | PASS | Demucs 4.0.1 CPU benchmark: 7/7 fixtures, bit-deterministic x3, garbage/unknown-model fail closed; promotion NOT performed — capability stays `requires_model`. | `LOCAL-09.json` |
| LOCAL-10 | PASS | Singing-F0 benchmark (pYIN / TorchCREPE / Basic Pitch vs analytic GT); all model-backed capabilities stay `requires_model`; unknown/blocked fail closed. | `LOCAL-10.json` |
| LOCAL-11 | PASS_WITH_BLOCKED_PROVIDER | allin1 uninstallable on Windows (madmom undeclared + natten no Windows build); librosa model-free reference PASS; `music.structure.allin1` stays `MISSING_DEPENDENCY`. | `LOCAL-11.json` |
| LOCAL-12 | PASS — NOT_ADOPTED | Essentia verified AGPL-3.0-only (0/218 wheels Windows); registry fail-closed (`CapabilityUnavailable`), no opt-in path. | `LOCAL-12.json` |
| LOCAL-13 | PASS (hardware gap recorded) | torch CPU axis measured (RTF 0.001-0.004, deterministic x3); CUDA/ROCm/MPS BLOCKED-absent-hardware; torch-free default boot proven (25 rows, torch never imported). | `LOCAL-13.json` |
| LOCAL-14 | PASS | AI Runtime live smoke via DeepSeek Anthropic-compatible endpoint: structured plan, registry-validated steps, invented/disallowed ids rejected; zero product/dependency changes. | `LOCAL-14.json` |
| LOCAL-15 | BLOCKED_ON_HUMAN_EVAL | Automated calibration complete (11 real licensed recordings + 5 labelled derived, 13 runs, 0 invalid / 0 unnecessary actions, fail-closed probes all rejected); human listening scorecard PENDING. | `LOCAL-15.json`, `LOCAL-15/SCORECARD.md` |
| LOCAL-16 | PASS | 11 closeout gates exit 0 (lock, sync, ruff x2, pyright, pytest, pnpm install, vitest, build, api:check, fresh-SQLite alembic). | `LOCAL-16.json` |

## 3. Final regression touch-up (post-Hidden Validation)

Frontend quartet had not been re-executed since LOCAL-16; re-run at HEAD `a303048`
(evidence: `20260912-2340/FINAL-REGRESSION/`):

| Gate | Command | Result |
| --- | --- | --- |
| 1 | `pnpm --dir apps/ops-web install --frozen-lockfile` | exit 0 |
| 2 | `rtk pnpm --dir apps/ops-web test:run` | exit 0 — 8 files / 63 tests passed |
| 3 | `pnpm --dir apps/ops-web build` | exit 0 — tsc clean, vite 365 ms |
| 4 | `pnpm --dir apps/ops-web api:check` | exit 0 — generated client in sync, no drift |

Supplementary Python artifacts recorded in the same dir: ruff check + format clean (exit 0);
full pytest first run 972 passed / 1 failed (`test_harness_alias_pinning.py::test_concurrent_moves_have_exactly_one_winner`,
timing flake under parallel load — passed isolated in 0.11 s), full-suite re-run
**973 passed / 0 failed / 23 skipped, exit 0** (85.24 s), matching the post-hidden
re-verification numbers exactly. Toolchain-class flake; no product change made or needed.

**Final gate numbers: Python — ruff check clean, ruff format clean (650 files), pyright 0 errors
(LOCAL-16), pytest 973 passed / 0 failed / 23 skipped. Frontend — install/vitest 63/63/build/api:check all exit 0.**

## 4. Hidden Validation (Phase 3)

| Field | Value |
| --- | --- |
| Pack | `audio-platform-v1.6.0-hidden-validation-pack.tar.xz`, manifest sha256 `948e86e42c1416c9b87888e8638c7b306f86e283dff3b37c42ad815fae0fdde0`; fixtures hash-verified; executed unmodified via its own runner; pack files untouched |
| Against | frozen HEAD `776e689372c88ec4ff6251893c74a0d9f354c3cf` |
| Result | **PASS** — run 2 (re-run); runner `summary.json` verbatim: `"pytest_exit": 0, "migration_exit": 0, "result": "PASS"`; pytest `22 passed in 3.70s` (0 skipped); `HV-MIG-001 PASS` |
| Production fixes | zero — no production code changed for the hidden run |
| Run-1 environment-only failures | system Python 3.14 (no venv scientific stack) resolved 3 skips; msys `/c/...` + `/tmp/...` path forms not openable by native Windows Python in the migration step |
| Environment-side mitigations (run 2) | executed under the project venv with the optional AVAILABLE scientific stack (numpy/scipy/soundfile/soxr per LOCAL-07); junction-resolvable TMPDIR for the migration step |

Evidence: `20260912-2340/HIDDEN-VALIDATION/` (`summary.json`, `pytest.log`, `migration.log`,
`environment.txt`, pack's own result tarball `audio-platform-v1.6-hidden-validation-20260913-052704.tar.gz`).

## 5. Provider adoption state

| Class | Items |
| --- | --- |
| ADOPTED (default runtime) | SQLite database; local filesystem object storage; DB-backed durable jobs (Redis/RQ removed and stays removed); FFmpeg-based audio transforms; scientific stack per LOCAL-07 pins: numpy, scipy, soundfile, librosa, pyloudnorm, soxr |
| ADOPTED (optional-when-configured) | PostgreSQL adapter (psycopg); S3-compatible object storage (SeaweedFS); Playwright browser smoke; AI Runtime port via DeepSeek Anthropic-compatible endpoint (no provider SDK in product) |
| NOT-ADOPTED (license-gated fail-closed) | Pedalboard (GPL-3.0-only); Essentia (AGPL-3.0-only) — registries never register them by default; execution without explicit license acceptance fails closed |
| REQUIRES_MODEL / unpromoted | demucs, torchcrepe, basic-pitch — benchmarked with pinned weights/checkpoints on CPU, capabilities stay `requires_model` (no promotion on synthetic fixtures); allin1 — blocked on Windows (madmom/natten chain), capability stays `missing_dependency` |

## 6. Unresolved risks

| Risk | State |
| --- | --- |
| LOCAL-15 human listening evaluation | Scorecard human columns (A/B preference, listening notes, engineer sign-off) PENDING — `runtime/v1.6-local-evidence/20260912-2340/LOCAL-15/SCORECARD.md`. Automated columns complete; no listening judgment is claimed. Final "VALIDATED" label is withheld until this human sign-off. |
| F-LOCAL-04-1 (medium, product divergence) | PG idempotent re-create of performer task / performance order raises `InternalError(InFailedSqlTransaction)` (failed-INSERT fallback re-SELECTs on the aborted transaction); idempotent on SQLite. Open for product fix. |
| GPU axes unmeasured | CUDA / ROCm / MPS never benchmarked — no such hardware on the validation machine; CPU axis only. |
| LOCAL-07 fail-open findings | truncated-WAV partial reads across 5 readers return partial data without error; noisereduce NaN-on-silence and huge 2D allocations. Recorded, unfixed (upstream-library behavior). |

## 7. Overall state

Engineering validation (LOCAL-00..16) **PASS**; Hidden Validation **PASS** (run 2, frozen HEAD `776e689`).
The v1.6.0 foundation baseline is release-ready as a *local-development validated baseline*.
The final **"VALIDATED"** label remains explicitly withheld pending LOCAL-15 human listening
sign-off, per that task's own semantics (automated tests do not replace listening evaluation).
