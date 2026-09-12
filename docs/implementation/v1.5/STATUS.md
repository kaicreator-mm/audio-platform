# STATUS — Audio Platform v1.5.0

> Source integration note (2026-09-11, updated by P0-00/P0-01): the previously deleted
> `packages/adapters/src/adapters/runtime/` package is RESTORED and import-verified via the uv
> environment; the v1.4 baseline is frozen in `BASELINE.md` (HEAD `0a70f20f...` + `uv.lock` sha256).
> P0-01 resolved the remaining release/documentation blockers: the outdated CLAUDE.md invariant in
> `tests/test_codex_harness.py` was replaced by the thin-delegate-entrypoint policy, the source
> package rule gained `scripts/source_package.py` + `tests/test_source_package.py` (allowlist /
> git-archive, forbidden-path gate), and line endings are pinned LF via `.gitattributes` +
> `tests/test_line_endings.py`.
> P0-02 (2026-09-11) froze the Harness contracts: new framework-neutral `packages/audio-harness`
> (workspace dep, `dependencies = []`) with `audio_harness.contracts` (registry identity,
> primitives taxonomy + kind/authority interlock, lifecycle, alias, typed JSON Rule AST, FormSpec
> allowlist, operation evidence DTO, canonical serialization + generated draft-2020-12 JSON
> Schemas). Freeze surface: `docs/contracts/harness-contracts.md`, decision `adr/0033`,
> executable freeze in `tests/test_harness_contracts.py` + `tests/test_harness_{rule,form,evidence}_contracts.py`;
> `tests/test_boundary.py` now pins `audio_harness` as a dependency-free root. The PostgreSQL-profile
> partial hang triage remains scheduled before P0-15.
> Full suite after P0-02: 464 passed, 10 skipped, 0 failed (10 skips = env-gated
> PostgreSQL/Redis integration tests).
> No Cairn, dx-service, or AI Runtime integration exists yet; the v1.5
> Harness tasks below remain TODO unless marked otherwise.
>
> Update (2026-09-12): P0-03, P0-04, P0-06, P0-07, P0-08, and P0-10 are implemented and
> passing the full suite (717 passed, 15 skipped, 0 failed). Persistence coverage reruns the
> shared scenarios on both the in-memory and SQLite backends; PostgreSQL integration tests are
> env-gated and skipped. P0-05 (alias resolution & snapshot pinning) is implemented as well.
>
> Update (2026-09-12): P0-05 delivers resolve-once alias resolution (`resolve_alias` returning
> an immutable `HarnessPin`), pinned-snapshot verification by `snapshot_id` only, CAS
> `move_alias` with lifecycle-transition checks and audit append, and an append-only
> thread-safe `InMemoryAliasAuditLog` (`packages/audio-harness/src/audio_harness/aliasing.py` +
> `packages/audio-harness/src/audio_harness/persistence/audit.py`). 60 new tests
> (`tests/test_harness_alias_pinning.py` plus SQLite reruns in
> `tests/test_harness_persistence_sqlite.py`) pass; the alias-audit SQL table is deferred to
> P0-09 application wiring.
>
> Update (2026-09-12): P0-09, P0-11, P0-12, P0-13, and P0-14 are implemented and passing the
> full suite. The seed harnesses (Source Inspection, Delivery QC) embed engineering-default
> thresholds that still await expert calibration — notably the streaming loudness window and the
> sample-rate/codec whitelists. `apps/ops-web` `src/app/App.test.tsx` carries one pre-existing
> environment failure unrelated to this batch (localStorage/jsdom). Differences between the
> OpenAPI document shape and the actual wire format are deliberately left for P0-15.
>
> Update (2026-09-12, P0-15 — P0 phase closed): the P0 integration / benchmark /
> architecture gate is DONE. Six local E2E chains now run over the real ops-api app
> (SQLite profile) in `tests/e2e/test_harness_p0_gate.py`: Source Inspection
> (register -> API resolve pin -> form plan/submit incl. deterministic fallback and
> server-side submission rejection -> rule evaluation over the pinned snapshot's
> delivered payload -> OperationEvidence), Delivery QC (same input diverges across
> r128-broadcast vs streaming-delivery exactly on the loudness target; unknown
> profile fails every profile rule closed), the AI Runtime fake path
> (AIExecutionPort + fake adapter, trace/operation id propagation on success,
> timeout and invalid-output, evidence `ai_runtime_operation_id`), alias-movement
> isolation (a pinned operation still verifies and evaluates under its ORIGINAL
> snapshot after a guarded promotion), and one durable `harness.replay` job through
> the real worker handler (report on disk, single expected decision-level diff,
> byte-identical rerun). P0 Release Gates are green per criterion — the mapping is
> executable in `tests/test_p0_architecture_gate.py` — and the compatibility-facade
> audit (`scripts/audit_p0_architecture.py`: AST public-surface diff against the
> frozen baseline `0a70f20f` plus a facade-free scan over the 57 new production
> modules) shows ZERO facade growth. The benchmark skeleton
> (`eval/harness/benchmark/run_benchmark.py`) measures rule-eval throughput,
> resolve latency, compile duration and replay reproducibility with REAL numbers
> and is explicitly UNCALIBRATED: no thresholds, no comparison against
> alternatives (that is P1-11). P0-11 leftovers closed: the OpenAPI document now
> declares the nested `{package, versions, aliases}` package wire shape
> (openapi.json + generated client regenerated, drift gates green), and the
> locale storage access is guarded (i18n.tsx) with a test-setup storage shim for
> jsdom environments lacking Web Storage — frontend vitest 63/63. Full suite
> after P0-15: 962 passed, 16 skipped, 0 failed; `scripts/codex-check.sh` exit 0.
> All P0 tasks are DONE; P1 may begin (one atomic task at a time).


| Task | Status | Depends | Title |
|---|---|---|---|
| P0-00 | DONE | 无 | Baseline Freeze & Task Guard |
| P0-01 | DONE | P0-00 | v1.4.1 Release & Documentation Closure |
| P0-02 | DONE | P0-00 | Freeze Domain Harness Contracts |
| P0-03 | DONE | P0-02 | Harness Persistence / UoW / Scoped Repositories |
| P0-04 | DONE | P0-02 | Harness Compiler & Progressive Resolver |
| P0-05 | DONE | P0-03, P0-04 | Harness Alias Resolution & Snapshot Pinning |
| P0-06 | DONE | P0-02 | Deterministic Rule Evaluator |
| P0-07 | DONE | P0-02 | Structured Form Backend Runtime |
| P0-08 | DONE | P0-02 | AI Runtime Port + Fake Adapter |
| P0-09 | DONE | P0-05 | Harness Application API & Read Models |
| P0-10 | DONE | P0-07 | Deterministic React Form Renderer |
| P0-11 | DONE | P0-09 | Harness Workbench Minimal UI |
| P0-12 | DONE | P0-05, P0-06 | Seed Harness — Source Inspection |
| P0-13 | DONE | P0-05, P0-06 | Seed Harness — Delivery QC |
| P0-14 | DONE | P0-05, P0-06 | Harness Replay Foundation |
| P0-15 | DONE | P0-01, P0-08, P0-09, P0-10, P0-11, P0-12, P0-13, P0-14 | P0 Integration / Benchmark / Architecture Gate |
| P1-01 | TODO | P0-15 | AudioOperation Aggregate + Context Builder |
| P1-02 | TODO | P1-01, P0-08 | Harness-driven Planner / Executor |
| P1-03 | TODO | P1-02 | DecisionPacket / Explainability / Evidence Integration |
| P1-04 | TODO | P1-03 | Professional Harness — Vocal Processing |
| P1-05 | TODO | P1-03 | Professional Harness — Mix Diagnosis |
| P1-06 | TODO | P1-03 | Professional Harness — Mixing |
| P1-07 | TODO | P1-03 | Professional Harness — Mastering |
| P1-08 | TODO | P1-03 | Professional Harness — Audio Repair |
| P1-09 | TODO | P1-03 | Goal-first Production Workbench + A/B UX |
| P1-10 | TODO | P0-15 | Compatibility Strangler Cleanup |
| P1-11 | TODO | P1-04, P1-05, P1-06, P1-07, P1-08, P1-09 | Professional Harness Benchmark Gate |
| P2-01 | TODO | P1-11 | Rule Lifecycle + Promotion Guards |
| P2-02 | TODO | P2-01, P0-14 | Rule / Harness Impact Replay |
| P2-03 | TODO | P2-01, P2-02 | Shadow Evaluation |
| P2-04 | TODO | P2-01, P2-02, P2-03 | Rule Review Workbench |
| P2-05 | TODO | P1-11 | Cairn Knowledge Port + KnowledgeBinding |
| P2-06 | TODO | P1-11 | dx-service Reasoning Port + HarnessProposal |
| P2-07 | TODO | P2-05, P2-06 | Knowledge Sync / Reasoning Durable Jobs |
| P2-08 | TODO | P2-02, P2-07 | Harness Proposal Validation / Replay / Promotion |
| P2-09 | TODO | P2-05, P2-06, P2-08 | Evolution Provenance & Audit Chain |
| P2-10 | TODO | P2-03, P2-04, P2-09 | Knowledge Evolution E2E |
| P2-11 | TODO | P2-10 | P2 Final Release Validation |
| P3-00 | TODO | P2-11 | Creative Harness Readiness Gate |
| P3-01 | TODO | P3-00 | Creative Semantics Contracts |
| P3-02 | TODO | P3-01 | Arrangement Harness |
| P3-03 | TODO | P3-01 | Composition Harness |
| P3-04 | TODO | P3-01 | Sound Design Harness |
| P3-05 | TODO | P3-02, P3-03, P3-04 | Creative Structured Interaction UI |
| P3-06 | TODO | P3-05 | Anti-homogenization / Creative Exception Regression |
| P3-07 | TODO | P3-06 | v1.5 Final Closeout |
