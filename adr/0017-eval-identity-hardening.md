# ADR-0017: Eval evidence binds an immutable spec-qualified snapshot

Status: accepted
Extends ADR-0012, ADR-0013 and ADR-0016
Supersedes ADR-0016 for the run schema and subjective coverage calculation

## Context

The first implementation of ADR-0016 made manifests and raw observations
persistent, but a Sol review found identity gaps before any real Phase-0 run
exists:

- a version-looking `spec_id` did not bind the actual thresholds and coverage
  rules used to evaluate a run;
- integer scores changed representation after a write/read round trip, changing
  `run_hash` without changing the measurement;
- `EvalRun` exposed a provenance hash while retaining mutable observation lists;
- writers could overwrite an already cited path;
- a 95% coverage declaration was effectively treated as 100%, because every
  manifest item separately had to meet the rater count;
- an under-reviewed item could still influence the aggregate value;
- failure examples and malformed UTF-8 handling were not deterministic parts
  of the promised exchange contract; and
- locator strings did not mechanically reject common temporary/secret forms.

These are expensive to repair after a run approves a provider or policy. There
is no real persisted evidence yet, so the migration cost is lowest now.

## Decision

### The spec is content-addressed

`EvalSpec.spec_hash` is the canonical hash of schema
`apx.eval-spec/v1`, its stable ID, manifest locator, every `MetricSpec` field in
declared order and every `EvalGate` field. Numeric configuration is normalized
to finite floats before hashing.

Run exchange advances to `apx.eval-run/v2`. Its header and canonical run payload
include both `spec_id` and `spec_hash`; loading refuses a supplied spec whose
content hash differs. The canonical gate-result payload advances to
`apx.eval-gate-result/v2`, because both its fields and coverage semantics have
changed. `GateResult`, `CoverageReport` and `Evidence` all carry `spec_hash`. A
version suffix remains useful to humans, but the suffix alone is not evidence
that the rules stayed unchanged.

Evidence itself has the explicit schema `apx.evidence/v1`. Any durable policy or
calibration document that embeds Evidence serializes this field with the
identity and hash fields; loaders reject another schema instead of guessing at
the shape. No real Evidence exists yet, so this is the point at which to freeze
its first persisted version.

Evidence construction verifies that the duplicated spec/run/candidate/dataset
and pass fields agree with the canonical run and result payloads before hashing.
`Evidence.verify()` checks both hashes and those identities. Hash fields are
lowercase SHA-256 values and `passed` is an actual boolean.

A policy that turns Evidence into permission must compare `spec_hash`, not only
the human-readable `spec_id`. In particular, the synthetic-voice `UseKey`
contains the exact expected spec hash, and that hash participates in the
approval lookup key alongside language, provider/model/checkpoint/mode and use
case. Evidence from a changed-but-same-ID spec cannot transfer to that key.

### Runs are immutable final snapshots

`EvalRun` is a frozen record containing tuples of frozen `Rating` and
`ObjectiveMeasure` records. Collection tooling may build ordinary temporary
lists, but it creates a new final `EvalRun` snapshot rather than mutating a
hashed run.

The exchange writers are create-only. They encode the complete payload before
opening the destination and refuse an existing path. A correction or additional
collection snapshot therefore receives a new `run_id` and path. There is no
overwrite flag in Phase 0 because the persistence seam cannot know whether an
existing path has already been cited by Evidence.

`eval_harness.exchange` remains the sole public I/O surface. Record-level JSONL
methods and compatibility aliases are removed before release.

### Coverage means items with enough observations

For each metric, an item is *observed* after one matching observation and is
*qualified* only after it reaches the metric's declared observation requirement:
one objective measure, or `min_unique_raters_per_item` subjective ratings.

The gate's `min_item_coverage` applies to qualified items. Aggregate values and
subjective disagreement use qualified items only. Pending or partially rated
items remain visible in `CoverageReport` but cannot move the score. This makes a
95% declaration mean exactly that: 19 fully rated items out of 20 may pass;
18 may not. It does not silently restore a 100% requirement.

### Canonical inputs produce deterministic results

Rating scores, objective values and spec numeric fields normalize to finite
floats at construction. Evaluation iterates canonical item/rater order and sorts
duplicate/invalid examples before placing them in failure strings. Reordering
JSONL rows therefore changes neither `run_hash` nor `result_hash`.

Invalid UTF-8 and encoding failures join all other exchange failures under
`EvalDataError`, preserving CLI exit status `2`.

### Durable references share one mechanical floor

`media_core` owns one generic durable-reference validator used by manifest
`storage_ref` and Evidence `run_ref`. It accepts repository-relative POSIX paths
and stable URIs. It rejects absolute or parent-traversing filesystem paths,
backslashes, `file:` URIs, user-info, query strings, fragments and control
characters. These checks reject common signed URL and embedded-secret forms;
human review remains responsible for secrets placed in an otherwise ordinary
path.

## Rejected alternatives

- **Trust `spec_id` plus Git history:** a detached Evidence record cannot prove
  which revision of an edited `v1` spec produced it.
- **Record `spec_hash` but compare only `spec_id` at approval:** this makes the
  hash audit decoration instead of an executable permission boundary.
- **Keep mutable runs and treat the hash as a snapshot:** the object presenting
  the hash could immediately disagree with it, violating the repository's deep
  immutability rule.
- **Let a separate rater check require every item:** this makes
  `min_item_coverage < 1` misleading and turns a declared 95% gate into 100%.
- **Include partial items in the mean:** one flattering, under-reviewed item
  could change a gate it was not qualified to enter.
- **Offer `overwrite=True`:** the local writer has no evidence registry and
  cannot prove that overwrite is still safe.
- **Accept signed URLs and promise they will remain valid:** expiry and embedded
  credentials are incompatible with durable, non-secret evidence.
- **Keep run schema v1 and add optional fields:** strict readers require exact
  fields; silently changing v1 would make the version identifier false.
- **Leave result and Evidence payloads unversioned:** hashes could still detect
  byte-level changes, but a future reader could not select the rules needed to
  interpret or migrate the record.

## Consequences

- Existing synthetic fixtures move to run schema v2, result schema v2 and
  explicit versioned Evidence with `spec_hash`; no real evidence migration is
  required.
- External collectors must create a new final run file for each snapshot or
  correction.
- A 95% subjective gate may pass with 5% missing items, but only fully rated
  items contribute to its value and all missing work remains visible.
- Threshold values, provider choices, Burmese ratings and rights decisions are
  unchanged; those still require real human/model evidence.
- Regression coverage lives in `tests/test_eval_exchange.py`,
  `tests/test_eval_coverage.py`, `tests/test_eval_evidence.py` and
  `tests/test_regressions.py`.
