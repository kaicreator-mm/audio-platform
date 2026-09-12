# ADR-0018: Phase-0 evidence requires a content-bound evaluation protocol

Status: accepted
Extends ADR-0012, ADR-0016 and ADR-0017

## Context

Content-addressing an `EvalSpec` is insufficient if the spec contains only
metric names, thresholds and coverage rules. A subjective score has no stable
meaning without its rater instructions and scale anchors; an objective value
has no stable meaning without its unit, reference annotations and calculation
procedure. Editing those instructions while retaining the same metric fields
would leave `spec_hash` unchanged and allow incomparable runs to approve the
same capability.

The manifest also records a `split`, but the runner previously evaluated every
row without declaring which split the spec intended. A mixed train/eval
manifest could therefore leak development items into a purported evaluation.

The actual Burmese-language rubric and reference-label protocol require human
review. The repository must represent that missing input and stop before PASS,
not manufacture plausible instructions.

## Decision

### Evaluation protocol is an explicit spec input

Every `EvalSpec` owns an `EvalProtocol` containing:

- `ref`: a durable repository-relative path or stable URI for the reviewed
  protocol document; and
- `protocol_hash`: the lowercase SHA-256 canonical content hash of that reviewed
  protocol, or `None` while the protocol is pending.

The protocol document covers the complete collection meaning for the spec:
rater eligibility and instructions, subjective scale anchors, objective
measurement definitions, reference-annotation rules and exclusion handling.
One binding covers all metrics because those rules are reviewed as one
experiment and changing any part must invalidate the whole spec.

`ref` and `protocol_hash` are part of `EvalSpec.canonical_payload()` and thus
`spec_hash`. The hash uses the repository's one canonical encoder; a future
protocol format may define a parsed canonical object, but it must not introduce
a second ad-hoc hashing implementation.

`protocol_hash=None` is a first-class draft state. Draft specs may load runs and
report observation/coverage problems so collection tooling can be exercised,
but `evaluate()` includes a blocking failure and `EvalRun.as_evidence()` cannot
produce Evidence. The checked-in Phase-0 specs remain draft until humans supply
and approve the protocols; synthetic tests use explicit fixture protocol
hashes and never count as product evidence.

### One run evaluates one declared split

`EvalSpec.dataset_split` names the single split used by that experiment and is
part of `spec_hash`. In Phase 0, every entry in the supplied manifest must match
that split. A mixed or wrong-split manifest is rejected rather than silently
filtered.

This keeps `dataset_hash` unambiguous: it names exactly the rows eligible for
the run. Supporting a multi-split manifest would require a separately hashed
selection view and is deferred until a real collector needs one.

## Rejected alternatives

- **Treat metric names as the protocol:** names such as `actionability` and
  `tone_error_rate` do not define rating anchors, units or annotation rules.
- **Rely on a version-looking protocol path:** editing a `v1` document in place
  recreates the same identity hole as trusting `spec_id` without `spec_hash`.
- **Invent the missing rubric now:** Burmese native-speaker judgment and
  reference-label conventions are human inputs, not values Codex may fill in.
- **Allow PASS and merely warn that the protocol is pending:** a warning can be
  ignored while Evidence permanently approves a provider or policy.
- **Silently filter a mixed manifest:** the run file and dataset hash would then
  describe more rows than the gate actually evaluated.

## Consequences

- The Phase-0 specs and CLI visibly remain blocked on reviewed evaluation
  protocols as well as real audio, annotations, ratings and provider outputs.
- Finalizing or changing a protocol changes `spec_hash`; existing Evidence does
  not transfer.
- Test-only specs must supply clearly synthetic protocol hashes before testing
  a passing path.
- A future multi-split collector requires a new ADR/schema rather than changing
  the meaning of the Phase-0 manifest implicitly.
