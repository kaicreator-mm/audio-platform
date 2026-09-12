# ADR-0016: Phase-0 eval runs are versioned, content-bound records

Status: accepted
Extends ADR-0012 and ADR-0013
Supersedes ADR-0014 only for the Evidence construction path and hash scope

## Context

The eval harness already knows how to calculate gates in memory, but Phase 0
needs to exchange real manifests, objective measurements and human ratings with
external collection processes. These records can approve a provider/model
binding, so an ambiguous or mutable file format would turn a passed gate back
into an unauditable string.

The expensive choices are the persistent identities and the seam that owns
them. File formatting and CLI presentation are replaceable; dataset, run and
evidence identities are not.

## Decision

### One persistence seam in eval-harness

`eval_harness.exchange` is the only public module that reads or writes eval
files. Its interface is:

```python
load_manifest(path) -> DatasetManifest
write_manifest(manifest, path) -> Path
load_run(path, *, spec, manifest) -> EvalRun
write_run(run, path) -> Path
```

The module also exposes one `EvalDataError(ValueError)` error family with file
and line context. Domain records and gate calculation remain in eval-harness;
the CLI does not parse JSON, calculate coverage or duplicate integrity rules.

There is no repository protocol, storage adapter or database seam in Phase 0.
The only implementation is local-file JSONL, so another abstraction would be
hypothetical.

### Versioned, strict JSONL

Both formats are UTF-8 JSONL. Writers emit a stable order and strict finite JSON;
readers reject unknown schema versions, unknown fields, non-object rows and
malformed records. Hashes use `media_core.canonical_data.content_hash`, never
the JSON bytes, so whitespace and file row order are not identity.

Required identity strings must be non-empty, contain no leading/trailing
whitespace and are otherwise preserved exactly.

Manifest v1 starts with:

```json
{"schema":"apx.dataset-manifest/v1","name":"...","version":"..."}
```

Every following row contains exactly `item_id`, `audio_hash`, `storage_ref`,
`annotation_hash`, `annotator_set`, `split`, `created_at` and `licence`.

Run v1 starts with:

```json
{"schema":"apx.eval-run/v1","spec_id":"...","candidate":"...","run_id":"...","dataset_hash":"..."}
```

Following rows have `kind="rating"` plus all `Rating` fields, or
`kind="objective"` plus all `ObjectiveMeasure` fields. One file is one candidate
run. Missing observations are represented by absence; there are no placeholder
scores and no merge/last-write-wins semantics.

The run file never stores `passed`, aggregate metric values or `Evidence`.
Those are recomputed from the current declared `EvalSpec` so a hand-edited
result file cannot assert its own approval.

The exchange module rejects file/schema/header failures, duplicate manifest
IDs and a run header that does not match the supplied spec or manifest. Once a
run is structurally loadable, observation problems remain eval-harness
integrity failures: ghost item IDs, duplicate observation keys, undeclared
metrics, metric/source mismatch, missing coverage and out-of-domain values all
produce a failed report rather than being silently dropped. This distinction
is what separates CLI exit `2` from exit `1`.

### Dataset identity is conservative

`dataset_hash` is the canonical hash of the schema identifier, manifest name,
manifest version, and entries sorted by `item_id`. Each entry contributes:

```text
item_id, audio_hash, storage_ref, annotation_hash,
annotator_set, split, licence
```

`created_at` is audit metadata and does not contribute: reconstructing the same
declared dataset at a different time must not change its identity. Every other
declared field does contribute. Relocating content, changing an annotator set,
split or licence therefore requires an explicit new manifest/version rather
than silently reusing old evidence. `storage_ref` must be durable and must not
be a temporary signed URL or contain a secret. Including `licence` in identity
records which dataset declaration was evaluated; it does not grant permission
or collapse rights policy into a technical gate.

### Candidate identity stays opaque but exact

Eval-harness requires a non-empty candidate string and preserves it byte for
byte. It does not parse provider or music vocabulary. The owning spike defines
the canonical candidate identity; for synthetic voice that remains
`provider/model@checkpoint+mode`. Evidence for one candidate never transfers to
another.

### Raw run and gate result are bound separately

An `EvalRun` has a canonical `run_hash` over the run schema identifier,
`spec_id`, `candidate`, `run_id`, `dataset_hash` and every raw observation.
Ratings are sorted by `(metric, item_id, rater_id)` and objective measurements
by `(metric, item_id)`; duplicate keys are invalid. Rating comments and
timestamps contribute to the payload. A `GateResult` has a canonical
`result_hash` over its complete dataclass mapping, with `MetricResult` values in
spec order and deterministic failure order, including ranking fields and
failures.

`media_core.Evidence` adds `run_ref` and `run_hash` alongside the existing
`result_hash`. `run_ref` is a durable, non-secret path/URI that locates the exact
persisted run; it is a locator and is not itself part of `run_hash`. A run kept
in the repository uses a repository-relative POSIX path; an external run uses a
stable URI, never a host-specific absolute path or temporary signed URL.

The only supported eval-harness construction path is
`EvalRun.as_evidence(run_ref)`. It evaluates the run, refuses a failed result,
and builds Evidence from both canonical payloads. `GateResult` alone cannot
create Evidence because it no longer contains enough information to bind the
raw observations. Failed runs remain auditable run records, but they are not
capability Evidence.

Evidence verification recomputes and checks both `run_hash` and `result_hash`.
Existing `passed` defence remains, but the supported factory always writes
`passed=True`.

### Coverage is structured eval-harness output

`EvalRun.coverage()` returns a frozen `CoverageReport` with one
`MetricCoverage` per declared metric. Each metric reports total/observed item
counts, coverage, required observations per item, minimum observations and
sorted pending items carrying `(item_id, observed, required)`.

Gate evaluation consumes this same structure; the CLI must not implement a
second coverage calculation or parse human-readable failure strings.

### CLI contract

The Phase-0 command is:

```text
apx eval-report --spec SPEC_ID --results RUN.jsonl [--manifest MANIFEST.jsonl]
```

The manifest defaults to the path declared by the selected spec. Output is
deterministic text in spec metric order and reports run/dataset identity,
coverage, pending items, every metric PASS/FAIL and aggregate gate reasons.

Exit status is part of the interface:

- `0`: the run loaded, passed integrity checks and passed every required gate;
- `1`: the run loaded but is incomplete or failed integrity/metric gates;
- `2`: usage, I/O, schema or header identity error prevented evaluation.

Machine-readable report output is deferred until a real consumer exists.

### Storage and privacy

Versioned dataset manifests belong in Git. Raw run files may contain rater IDs
or comments and are not committed by default. A human must approve any
de-identification/publication decision. Evidence may be committed only with a
stable `run_ref` and hashes; synthetic fixtures remain clearly marked as test
data and can never become product evidence.

Once Evidence cites a run, that run is immutable. A correction creates a new
run ID, run file and Evidence record.

## Rejected alternatives

- **Single JSON document:** less diff/stream friendly for external collection;
  JSONL already matches manifests and permits bounded line diagnostics.
- **CSV as the canonical format:** convenient for one collector but cannot
  safely carry mixed record types and run identity. A CSV adapter may be added
  only when a real collector requires it.
- **I/O methods spread across records and CLI:** duplicates parsing and
  validation knowledge; deleting the exchange module would make that
  complexity reappear in every caller.
- **Persisting PASS/FAIL:** trusts the file instead of the gate and recreates a
  fabricated approval path.
- **Hashing only aggregate results:** allows raw ratings to drift while Evidence
  still verifies.
- **Hashing JSON bytes:** makes whitespace and row ordering part of identity and
  violates ADR-0013's single canonical encoder.
- **A storage/repository protocol now:** there is one local-file implementation,
  so the seam would be hypothetical.
- **Automatic Git storage for raw ratings:** makes a privacy/consent decision the
  repository cannot manufacture.

## Consequences

- `DatasetManifest` becomes a pure data record; its current JSONL convenience
  methods move behind `eval_harness.exchange`.
- Adding `run_ref` and `run_hash` changes the Evidence schema before any real
  Phase-0 evidence exists, avoiding a later evidence migration.
- Storage relocation or manifest metadata changes deliberately invalidate the
  conservative dataset identity and require a reviewed new version.
- CLI tests can exercise the same exchange and evaluation interfaces as all
  other callers.
- Implementation and false-green tests are tracked by
  `docs/exec-plans/active/0001-phase0-real-evals.md`.
