# Wire Phase 0 to real evaluation inputs

Status: active
Owner: Codex + human-provided data/ratings

## Goal

Turn the existing Phase-0 eval contracts into reproducible runs against real manifest items and candidate bindings,
without fabricating Burmese ratings, benchmark values or provider capabilities.

## Why now

The architecture scaffold is frozen. The next uncertainties are empirical: diagnosis usefulness, Burmese singing
alignment, and synthetic-voice intelligibility/tone behavior. These gates decide later implementation choices.

## Scope

- versioned manifest format/loader for real eval item identities
- runner persistence/import/export needed to collect real objective and subjective measurements
- CLI commands that show dataset coverage, missing ratings and gate results
- exact evidence linkage from passed runs to approved bindings/calibrations
- fixture-backed tests that use synthetic test data only to verify mechanics, never as product evidence

## Non-goals

- choosing a production alignment/F0/separation checkpoint before its benchmark
- inventing Burmese native-speaker ratings
- production synthetic-voice integration
- web UI/database/Temporal
- Phase 2 features

## Source-of-truth files

- `AGENTS.md`
- `ARCHITECTURE.md`
- `adr/0006-benchmark-phasing.md`
- `adr/0012-eval-gates.md`
- `adr/0014-evidence.md`
- `adr/0016-phase0-eval-persistence.md`
- `adr/0017-eval-identity-hardening.md`
- `adr/0018-content-bound-eval-protocol.md`
- `adr/0019-exact-evidence-authorization.md`
- `adr/0020-synthetic-voice-preflight-and-project-scope.md`
- `adr/0021-loaded-eval-protocol-content.md`
- `adr/0022-deterministic-private-eval-snapshots.md`
- `tools/eval-harness/`
- `eval/burmese-music/manifests/`
- `eval/burmese-music/protocols/`

## Acceptance criteria

- [x] A manifest can be loaded from a versioned file with stable item IDs and content/storage references.
- [x] Manifest and run files implement the strict versioned JSONL contracts in ADR-0016/0017.
- [x] Duplicate/ghost items and duplicate `(item, rater, metric)` submissions are rejected mechanically.
- [x] Every required metric reports coverage and pass/fail separately; the aggregate gate cannot hide a failed
       secondary metric.
- [x] Subjective metrics count unique raters per item and weight items equally.
- [x] Objective metric value domains are validated.
- [x] A passed run produces versioned `Evidence` that binds the exact spec, raw run hash, computed result hash and
      durable run reference; failed runs cannot produce Evidence.
- [x] A run is an immutable snapshot; versioned writers are create-only and cannot overwrite a cited path.
- [x] Qualified-item coverage, aggregation and disagreement share one declared meaning; partial items cannot move
      the gate.
- [x] A same-ID spec change, protocol change, dataset change or split change invalidates the run/evidence binding.
- [x] A missing human-reviewed evaluation protocol is an executable gate failure rather than an assumed rubric.
- [x] A protocol can become ready only by strict loading of its actual JSON content; callers cannot type a hash.
- [x] Provider bindings, diagnostics and calibrations require Evidence matching an exact spec ID, spec hash and
      candidate rather than accepting any passed run.
- [x] Synthetic-voice Evidence binds language, provider/model/checkpoint/mode and use case in a structured candidate
      identity, with full provider binding checked before execution.
- [x] Clone licences match the exact request project as well as performer, kind and date.
- [x] Invalid duplicate observation order changes neither run nor result identity, and raw product runs are ignored
      by Git by default.
- [x] `apx` can report pending items/ratings and final gate reasons from a real manifest.
- [x] Tests cover malformed exchange data, coverage gaps, source mismatches and result-only Evidence attempts.
- [x] The equivalent `scripts/codex-check.sh` passes in a clean Docker Python 3.12 environment; `make` is not
      installed in the host shell.

## Work breakdown

- [x] Freeze manifest/run serialization, identity, persistence seam and CLI semantics in ADR-0016.
- [x] Implement `eval_harness.exchange` manifest serialization/loader.
- [x] Implement the ADR-0016 result import/export format for external/manual rating collection.
- [x] Add structured coverage plus the `apx eval-report` command.
- [x] Bind Evidence to the raw run and computed result, only from a passed `EvalRun`.
- [x] Add regression tests for malformed manifests and rating/result duplication.
- [x] Complete the Sol review hardening in ADR-0017: exact spec identity, immutable/create-only records,
      deterministic results, qualified coverage and durable-reference validation.
- [x] Add the ADR-0018 executable boundary for content-bound protocols and one exact dataset split.
- [x] Complete the final Sol dual review in ADR-0019–0022: exact Evidence authorization, project-scoped/preflighted
      synthetic execution, loaded protocol content, deterministic duplicates and raw-run privacy.
- [ ] Obtain human-reviewed protocol documents and set their canonical hashes in the three checked-in specs.
- [ ] Run with the first human-provided alignment/synthetic-voice manifest.
- [ ] Record real results and resulting model/provider decisions in a new evidence artifact/ADR as appropriate.

## Validation

```bash
make preflight
make arch
make check
uv run apx specs
```

## Human/data blockers

The final three work items require reviewed rating/measurement protocols, real Burmese audio, hand
labels/native-speaker ratings, and candidate/provider outputs. Codex must stop at this boundary and report exactly
what is missing rather than substituting estimates. Until reviewed protocol JSON files are supplied and loaded,
built-in specs report the missing protocol and cannot PASS or produce Evidence.

## Decision log

- 2026-08-26: Start from the hardened scaffold; architecture remains frozen while empirical gates are unresolved.
- 2026-08-26: ADR-0016 freezes strict JSONL exchange, conservative manifest identity, raw-run/result Evidence
  binding, the eval-harness persistence seam and CLI exit semantics before implementation begins.
- 2026-08-26: Implemented the ADR-0016 seam, immutable coverage snapshots, `eval-report`, and two-hash Evidence
  construction; validation passes locally and through Docker.
- 2026-08-27: Sol standards/spec review found mutable/overwriteable evidence, unbound spec definitions,
  non-deterministic failure surfaces and locator gaps. ADR-0017 supersedes the affected run/coverage contracts.
- 2026-08-27: A full evidence-chain audit found that metric thresholds did not bind the collection protocol and
  manifests did not select a split. ADR-0018 makes both explicit and blocks PASS while human protocol review is
  pending.
- 2026-08-27: The final Standards/Spec review found unrelated-evidence authorization, omitted synthetic use-case and
  project scope, post-side-effect binding checks, caller-asserted protocol hashes, duplicate-order drift and a
  missing privacy ignore boundary. ADR-0019–0022 close those contracts before any real Evidence exists.
- 2026-08-27: After final hardening, local Ruff/format/Pyright and 150 tests pass. A clean Python 3.12 Docker
  environment passed preflight, 13 architecture/vocabulary tests and the same 150-test full gate; the temporary
  validation container was removed.
- 2026-08-27: Hardened the shared freeze helper discovered during the follow-up audit: direct
  `FrozenMapping` construction now uses canonical-data validation, and `to_dict()` recursively thaws mappings
  nested inside sequences; regression coverage added. Delivery pre-check reporting and capability derivation also
  received focused contract coverage.

## Results / follow-ups

High-cost persistence, exact authorization, rights/preflight, identity, coverage and protocol-boundary decisions
are implemented and pass local plus clean Docker gates. The follow-up freeze-helper audit and delivery-precheck
contract coverage also pass the 154-test local/Docker gate. Real runs and resulting provider/model decisions remain
blocked on human-reviewed protocols, human-supplied data and ratings.
