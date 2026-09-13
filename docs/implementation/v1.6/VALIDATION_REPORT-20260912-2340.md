# v1.6.0 Final Validation Report

Run id: `20260912-2340` · Status: **engineering validation PASS + Hidden Validation PASS** ·
Final "VALIDATED" baseline label: **withheld pending LOCAL-15 human sign-off** (see Unresolved risks).

## 1. Run identity

| Field | Value |
| --- | --- |
| Run id | `20260912-2340` (opened 2026-09-12 23:40 UTC+8; closed 2026-09-13 UTC+8) |
| Branch | `v1.6-local-validation` |
| Pre-fix frozen validation HEAD | `776e689372c88ec4ff6251893c74a0d9f354c3cf` (Hidden Validation run 2 pack executed against this exact tree) |
| Pre-closeout HEAD (final regression) | `a303048c8a9753b8915031643b50956dbe461294` |
| Report closeout commit | `008fde3` (docs-only; the initial baseline packages were built from this tree) |
| Post-freeze fix commit | `40730c7` — truncation fail-closed (LOCAL-07 finding); Hidden Validation run 3 **PASS** at this commit |
| Post-freeze fix commits 2/3 | `79d29da` — noisereduce fail-closed + per-channel dispatch (LOCAL-07 findings); `c1945d7` — F-LOCAL-04-1 PG idempotency fix; Hidden Validation run 4 **PASS** at `c1945d7` |
| Packaged baseline commit | `8c6b605` (content commit consolidating all three post-freeze fixes; the validated-baseline archives below are built from this exact tree; the branch HEAD is the docs-only follow-up recording the new hashes) |
| Machine | Windows 11 Pro (10.0.26200, x64), AMD Ryzen 7 7840HS 8C/16T, 55.19 GB RAM, no NVIDIA/ROCm/MPS GPU |
| Evidence root | `runtime/v1.6-local-evidence/20260912-2340/` (untracked; hashes in `docs/implementation/v1.6/local-validation/EVIDENCE-INDEX.md`) |
| Evidence archives | `audio-platform-v1.6.0-local-evidence-20260912-2340.tar.xz`, `audio-platform-v1.6-hidden-validation-20260913-052704.tar.gz` |

## 2. Packaged deliverables (refreshed after post-freeze fixes 1–3)

Location: `C:\Dev\vCode\validation_runs\audio-platform\20260912-2340\`; checksums in
`SHA256SUMS.txt` (mirrored to `runtime/v1.6-local-evidence/20260912-2340/DELIVERABLES-SHA256SUMS.txt`).
The two baseline archives were regenerated from the packaged commit `8c6b605`, which contains all
three post-freeze fixes (`40730c7` truncation, `79d29da` noisereduce, `c1945d7` F-LOCAL-04-1) plus
their consolidation docs; Hidden Validation run 4 PASS covers this code state at `c1945d7`.
Superseded packages built at `008fde3` and `95a5492`. The two evidence archives are immutable
closeout records, byte-identical to their first publication.

| File | Bytes | sha256 |
| --- | --- | --- |
| `audio-platform-v1.6.0-validated-baseline.tar.xz` | 803420 | `36953f4c7e41f5ed65ae82b1d45bf20fef0805db3b9b80a0cad62c32b8eb1df8` |
| `audio-platform-v1.6.0-validated-baseline.zip` | 1518868 | `d40aec0f91931213827ebc1f264e63379765ba96010a9f56d36d23a2fe9bdc07` |
| `audio-platform-v1.6.0-local-evidence-20260912-2340.tar.xz` (evidence, unchanged) | 1079428 | `e9bc0a15beb233a25cc81d233ff541932c6ee27162c57a573e13338cd8cfc6f3` |
| `audio-platform-v1.6-hidden-validation-20260913-052704.tar.gz` (evidence, unchanged) | 624 | `174a1ea8884d9742e985c8b141da7cd8408c48eb29caf00db261c82ae4cb47ff` |

## 3. Per-task verdicts (LOCAL-00 .. LOCAL-16)

| Task | Verdict | One-line outcome | Evidence |
| --- | --- | --- | --- |
| LOCAL-00 | PASS | Workspace identity + baseline integrity recorded (HEAD, git status, OS/CPU/RAM/GPU). | `LOCAL-00.json` |
| LOCAL-01 | PASS | Locked deps (`uv lock --check`, `uv sync --locked`) + ruff check/format, pyright, pytest gates exit 0; first-run BLOCKED state fixed with recorded fixes. | `LOCAL-01-FIX.json` |
| LOCAL-02 | PASS | Frontend toolchain quartet exit 0 (install, vitest 63/63, build, api:check); one timing flake fixed mechanically in test setup. | `LOCAL-02.json` |
| LOCAL-03 | PASS | SQLite release profile: fresh DB to alembic head `0021_standalone_job_runtime` (28 tables), 14/14 live scenario steps (crash->reconcile->retry, claim race 1 winner, CAS, restart recovery), uvicorn 200s with zero PG/Redis/S3. | `LOCAL-03.json` |
| LOCAL-04 | PASS | PostgreSQL optional backend on shared `postgres-18`: integration 10/10, cross-module parity 27/27, SQLite-default independence (16 skipped with no env); finding F-LOCAL-04-1 recorded (fixed post-freeze, §11). | `LOCAL-04.json` |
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

## 4. Final regression touch-up (post-Hidden Validation)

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

Post-fix-2/3 consolidated re-verification (all production fixes through `c1945d7`): ruff check +
format clean, pyright 0 errors; full pytest **999 passed / 0 failed / 36 skipped** with the optional
scientific stack present (numpy/scipy/soundfile/soxr), **978 passed / 0 failed / 57 skipped** with
the dev-locked venv restored (optional-stack tests skip by design); venv freeze diff before/after
the run empty. Hidden Validation run 4 PASS at `c1945d7` (§5).

## 5. Hidden Validation (Phase 3)

| Field | Value |
| --- | --- |
| Pack | `audio-platform-v1.6.0-hidden-validation-pack.tar.xz`, manifest sha256 `948e86e42c1416c9b87888e8638c7b306f86e283dff3b37c42ad815fae0fdde0`; fixtures hash-verified; executed unmodified via its own runner; pack files untouched |
| Against | frozen HEAD `776e689372c88ec4ff6251893c74a0d9f354c3cf` |
| Result | **PASS** — run 2 (re-run); runner `summary.json` verbatim: `"pytest_exit": 0, "migration_exit": 0, "result": "PASS"`; pytest `22 passed in 3.70s` (0 skipped); `HV-MIG-001 PASS` |
| Re-runs after post-freeze fixes | run 3 at `40730c7` (truncation fail-closed) **PASS** — `22 passed in 3.70s`; run 4 at `c1945d7` (noisereduce + F-LOCAL-04-1 fixes) **PASS** — `22 passed in 3.61s`, `HV-MIG-001 PASS`, manifest sha256 unchanged. All runs 0 skipped. |
| Production fixes | zero — no production code changed for the hidden run |
| Run-1 environment-only failures | system Python 3.14 (no venv scientific stack) resolved 3 skips; msys `/c/...` + `/tmp/...` path forms not openable by native Windows Python in the migration step |
| Environment-side mitigations (run 2) | executed under the project venv with the optional AVAILABLE scientific stack (numpy/scipy/soundfile/soxr per LOCAL-07); junction-resolvable TMPDIR for the migration step |

Evidence: `20260912-2340/HIDDEN-VALIDATION/` (`summary.json`, `pytest.log`, `migration.log`,
`environment.txt`, pack's own result tarball `audio-platform-v1.6-hidden-validation-20260913-052704.tar.gz`).

## 6. Provider adoption state

| Class | Items |
| --- | --- |
| ADOPTED (default runtime) | SQLite database; local filesystem object storage; DB-backed durable jobs (Redis/RQ removed and stays removed); FFmpeg-based audio transforms; scientific stack per LOCAL-07 pins: numpy, scipy, soundfile, librosa, pyloudnorm, soxr |
| ADOPTED (optional-when-configured) | PostgreSQL adapter (psycopg); S3-compatible object storage (SeaweedFS); Playwright browser smoke; AI Runtime port via DeepSeek Anthropic-compatible endpoint (no provider SDK in product) |
| NOT-ADOPTED (license-gated fail-closed) | Pedalboard (GPL-3.0-only); Essentia (AGPL-3.0-only) — registries never register them by default; execution without explicit license acceptance fails closed |
| REQUIRES_MODEL / unpromoted | demucs, torchcrepe, basic-pitch — benchmarked with pinned weights/checkpoints on CPU, capabilities stay `requires_model` (no promotion on synthetic fixtures); allin1 — blocked on Windows (madmom/natten chain), capability stays `missing_dependency` |

## 7. Unresolved risks

| Risk | State |
| --- | --- |
| LOCAL-15 human listening evaluation | Scorecard human columns (A/B preference, listening notes, engineer sign-off) PENDING — `runtime/v1.6-local-evidence/20260912-2340/LOCAL-15/SCORECARD.md`. Automated columns complete; no listening judgment is claimed. Final "VALIDATED" label is withheld until this human sign-off. |
| F-LOCAL-04-1 (medium, product divergence) | **CLOSED post-freeze** at `c1945d7` — fresh-connection idempotent re-create fallback in all 3 affected methods (§11); PG integration suite 12/12; facade audit PASS. |
| GPU axes unmeasured | CUDA / ROCm / MPS never benchmarked — no such hardware on the validation machine; CPU axis only. |
| LOCAL-07 fail-open findings | Truncated-WAV partial reads: **closed post-freeze** by the provider-layer truncation guard (§9). noisereduce NaN-on-silence and huge 2D allocations: **closed post-freeze** at `79d29da` (§10). |

## 8. Overall state

Engineering validation (LOCAL-00..16) **PASS**; Hidden Validation **PASS** (run 2 at frozen HEAD
`776e689`; runs 3 and 4 PASS at every post-freeze fix commit through `c1945d7`).
All LOCAL-07 fail-open findings and F-LOCAL-04-1 are closed with typed fail-closed behavior and
regression coverage. The v1.6.0 foundation baseline is release-ready as a *local-development
validated baseline*. The final **"VALIDATED"** label remains explicitly withheld pending LOCAL-15
human listening sign-off, per that task's own semantics (automated tests do not replace listening
evaluation).

## 9. Post-freeze change — truncation fail-closed (LOCAL-07 finding)

Applied after the freeze in commit `40730c7` ("fix(providers): fail closed on truncated audio")
because the finding recorded a product-side fail-open, not just an
upstream observation. Hidden Validation was re-run at the post-freeze fix commit `40730c7` (run 3).

**Root cause.** Third-party readers accept truncated containers and return partial data:
soundfile/librosa/pyloudnorm/soxr (libsndfile), noisereduce (scipy.io.wavfile), and — measured
during this fix — ffmpeg (exits 0 with empty stderr at `-loglevel error` and writes only the
decodable prefix). libsndfile additionally clamps WAV/AIFF `info.frames` to whatever bytes are
physically present, so header-vs-decoded comparisons cannot detect WAV truncation at all
(measured: half-truncated PCM WAV reports 22039 declared and 22039 decoded frames; AIFF 22036/22036).

**Design.** Two layers behind the existing typed-error taxonomy, public signatures unchanged:

1. Container byte-level integrity probe in `require_source()` (`audio_providers/_util.py`) —
   the single choke point every provider path already passes through (scientific, repair,
   torchaudio, pedalboard, ffmpeg incl. `FFmpegLoudnessMeter`). RIFF/WAVEX: data-chunk declared
   bytes vs file size; RF64 via `ds64`; AIFF/AIFC via FORM/SSND; Ogg via a structural page walk
   requiring a complete end-of-stream (EOS-flagged) final page — a flag scan alone is insufficient
   because cutting inside the final page leaves the EOS flag readable. Unknown-size sentinels
   (0 / 0xFFFFFFFF) are skipped, never mislabeled. New typed error: `AudioTruncationError(ValueError)`
   in `audio_kernel.capabilities`; message names the failed check with declared vs present values.
2. Validated decode `read_audio()` (same module) — every `sf.read` site now compares decoded
   frames against the declared count. Shortfall raises `AudioTruncationError` (also catches FLAC
   short decodes should libsndfile ever stop raising natively). MP3 is estimate-based, so it gets
   a one-sided tolerance: decode shortfall within `max(2% of declared, 0.25 s)` is accepted,
   anything larger rejected. ffmpeg `transcode`/`filter_audio` additionally verify the rendered
   duration against the declared source duration (one-sided, same tolerance class) because ffmpeg
   itself exits 0 on truncated input.

**False-positive guard (measured, drove the design).** Valid files must keep loading: WAV
44100/44100, FLAC 44100/44100, MP3 (Xing) 44100/44100, OGG/Vorbis 44100/44100, Opus 48000/48000.
A valid Xing-less CBR MP3 decodes 46080 against a 46306 estimate (+0.49% error) — hence a 2%
one-sided tolerance instead of equality; a 50%-truncated sibling decodes 21888 against 23153
(−5.5%) and is rejected. Truncation at an exact compressed frame/page boundary with no Xing tag is
physically undetectable (no container-declared length) and is out of scope for any reader.
Residual: `audio.pcm.info` is a metadata probe and reports the container-declared count for
FLAC/MP3 (not byte-verifiable without full decode); every decode path rejects.

**Coverage.** Truncated WAV now fails typed on: audio.pcm.info, audio.array.numpy,
audio.analysis.signal/spectral/rhythm, audio.loudness.pyloudnorm, audio.pitch.pyin,
audio.resample.soxr, audio.resample.torchaudio, audio.repair.spectral_gate, and the ffmpeg
effect/transform paths. Regression tests: `tests/test_audio_truncation_failclosed.py`
(24 tests: 18 run + 6 availability-gated skips in the dev-locked venv; full-stack behavior
proven via the LOCAL-07 cleanenv matrix below). All valid-format loads keep passing.

**Evidence** (`runtime/v1.6-local-evidence/20260912-2340/POSTFREEZE-TRUNCATION/`, hashes in
EVIDENCE-INDEX.md): pre-fix behavior matrices (`behavior-matrix.json`,
`behavior-matrix-extended.json`), full-stack provider-layer closure matrix
(`postfreeze-matrix.json` — verdict CLOSED: 8 decode capabilities × 4 truncated fixtures all
reject, all valid fixtures load), gate logs (ruff clean, pyright 0 errors, pytest 991 passed /
0 failed / 29 skipped — baseline 973/0/23 plus 18 new running + 6 new gated-skip tests),
`pip-freeze-after.txt` (no dependency drift; uv.lock untouched).

**Hidden Validation run 3 (post-freeze fix commit `40730c7`):** `{"pytest_exit":0,"migration_exit":0,"result":"PASS"}`
— log at `C:\Dev\vCode\hidden_validation\audio-platform\v1.6.0\runs\run3-postfreeze.log`.

## 10. Post-freeze change — noisereduce fail-closed + bounded memory (LOCAL-07 findings)

Applied in commit `79d29da` ("fix(providers): noisereduce spectral gate fails closed, per-channel
1D dispatch"). Capability: `audio.repair.spectral_gate` (`audio_providers/repair.py`).

**Root causes (measured, noisereduce 3.0.3).**
1. *Silence → NaN artifact*: on pure silence the SpectralGate STFT smoothing divides by an
   all-zero array, yielding all-NaN output; the pre-fix provider wrote it via `sf.write`, where
   PCM_16 quantization produced a full-scale DC file (all 220500 samples −1.0, 441044 B) and
   returned success.
2. *2D memory bomb*: `SpectralGate` treats 2D axis 0 as channels, so (frames, channels)-layout
   input builds a padded `(n_frames, chunk_size+2*padding)` float64 chunk — reproduced byte-exact:
   `MemoryError ... 98.6 GiB ... (220500, 60002) float64` (5 s stereo) and 1.16 TiB (60 s).
   Honest nuance: the pre-fix call shape (`y=audio.T`, (channels, frames)) happened to survive via
   noisereduce's undocumented 2D loop — one layout mistake away from the bomb; the provider no
   longer depends on that undocumented behavior.

**Fix.** Per-channel 1D dispatch for multichannel input (bounded memory, bit-identical to the 1D
mono path — `np.array_equal` verified against 1D mono, (1,N) mono-2D, and the working (channels,
frames) batch path); input and reduced output are validated finite BEFORE any artifact write;
non-finite results raise the new typed `AudioNonFiniteError` (`audio_kernel.capabilities`) with no
file left on disk. Public signatures unchanged; no dependency changes. Note: noisereduce still
emits an upstream RuntimeWarning on silence (computation is intentionally not substituted).

**Measured before/after** (throwaway venv, noisereduce 3.0.3 / numpy 2.4.6 / scipy 1.17.1 /
soundfile 0.14.0): 5 s stereo 98.6 GiB MemoryError → 0.39 s / 68.6 MiB peak (tracemalloc);
60 s stereo 1.16 TiB → 4.84 s / 201.9 MiB; 5 s silence NaN-artifact "success" → typed error in
0.22 s, zero artifacts.

**Tests/validation.** `tests/test_noisereduce_failclosed.py` (6 tests; real-stack run 6/6; skip
cleanly when noisereduce is absent). Targeted trio (new module + truncation + capabilities) 27
passed / 18 skipped / 0 failed in the dev-locked venv; ruff + format + pyright clean at the fix.
Evidence: `runtime/v1.6-local-evidence/20260912-2340/POSTFREEZE-NOISEREDUCE/` (summary.json,
probe/measure scripts + logs, transcripts, freezes of both envs).

## 11. Post-freeze change — F-LOCAL-04-1 PostgreSQL idempotency fix

Applied in commit `c1945d7` ("fix(burmese-music): idempotent re-create fallback survives
PostgreSQL aborted transaction").

**Root cause.** In `SqlAlchemyLibraryRepository`, three create methods caught a failed INSERT and
re-SELECTed the existing row on the SAME connection inside `with engine.begin()`:
`create_qc_result`, `create_performer_task`, `create_performance_order` (a full-class audit found
3 instances — one more than the LOCAL-04 finding). On PostgreSQL the failed INSERT aborts the
transaction, so the fallback SELECT raises `InternalError(InFailedSqlTransaction)` instead of
returning the existing row; SQLite's statement-level rollback hides the bug. Other create_*/
transition_*/CAS methods verified unaffected (check-before-insert, rowcount-UPDATE, or no fallback
query); `create_song` already used the correct pattern.

**Fix.** New private helper `_existing_after_failed_insert` performs the fallback lookup on a
FRESH connection (the file's PG-proven convention); chosen over `begin_nested()` because
pysqlite's default driver mode has documented SAVEPOINT limitations that would risk the
standalone-SQLite default profile. Semantics preserved exactly: existing row returned on
idempotent re-create; `RuntimeError("content_conflict")` when identity fields differ; original
error re-raised when no row exists; first-create unchanged; result shapes unchanged. The protected
facade public surface is untouched (`scripts/audit_p0_architecture.py` PASS, identical member
counts).

**Tests/validation.** `tests/internal_app/test_idempotent_recreate.py` (7 SQLite contract tests)
+ 2 new PG-gated tests in `tests/internal_app/test_postgresql_integration.py` (red-before-fix with
exactly `InFailedSqlTransaction` — evidence `pg-red-before-fix.log`; green after). PG integration
suite 12/12 (490 s, DB `audio_platform_fix04` on the shared container); constraints/indexes/
harness-persistence PG modules 17/17; architecture audit exit 0; ruff/format/pyright clean.
Environment note recorded: Docker's port-forward currently binds IPv4-only (`::1:15432` times
out) — `127.0.0.1` URLs avoid it; environment-class, not the fix.
Evidence: `runtime/v1.6-local-evidence/20260912-2340/F-LOCAL-04-1/`.

**Hidden Validation run 4 (post-fix HEAD `c1945d7`):** `{"pytest_exit":0,"migration_exit":0,"result":"PASS"}`
— pytest `22 passed in 3.61s` (0 skipped), `HV-MIG-001 PASS`; log at
`C:\Dev\vCode\hidden_validation\audio-platform\v1.6.0\runs\run4-postfreeze2.log`; artifacts
`run4-*` under `20260912-2340/HIDDEN-VALIDATION/`.
