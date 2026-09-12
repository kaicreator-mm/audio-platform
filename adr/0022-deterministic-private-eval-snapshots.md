# ADR-0022: Eval snapshot identity is fully ordered and raw runs are private by default

Status: accepted
Extends ADR-0016 and ADR-0017
Supersedes ADR-0017 for observation ordering and run/result schema versions

## Context

ADR-0017 promised row-order-independent hashes, but ratings were sorted only by
`(metric, item, rater)` and objective measures by `(metric, item)`. Invalid
duplicate keys therefore retained input order; last-write-wins helper maps and
the resulting failed report could change hashes when the same rows were
reversed. Invalid runs cannot authorize a capability, but they are still
auditable records and must have one identity.

ADR-0016 also declared raw ratings private by default without a repository
ignore boundary, making accidental staging easy.

## Decision

Canonical run payloads, exchange writers, and evaluation helper maps use one
total sort key. Ratings add score, null/comment distinction, comment, and
timestamp after the logical duplicate key. Objective measures add value after
their logical duplicate key. Duplicate logical keys still fail integrity; the
extra fields choose deterministic ordering and deterministic failed aggregates,
not an aggregation policy.

`RUN_SCHEMA` advances to `apx.eval-run/v3` and `RESULT_SCHEMA` to
`apx.eval-gate-result/v3`. Any future change to canonical identity,
qualification, aggregation, or gate semantics must advance the affected schema
rather than silently reinterpreting existing hashes.

Raw product runs use `eval/<vertical>/runs/` and that directory is ignored by
Git. Publication or de-identification remains a human decision. Stable external
storage plus a durable `run_ref` is allowed; test fixtures remain explicitly
synthetic.

## Rejected alternatives

- **Ignore order because duplicates fail:** failed runs and their diagnostics
  are still content-addressed audit records.
- **Drop duplicates before hashing:** erases the exact defect being audited.
- **Use source row number as a tie-break:** makes row order identity again.
- **Commit raw runs and rely on reviewer vigilance:** rater IDs/comments can be
  staged before review.
- **Keep schema v2:** changes the meaning of its promised canonical ordering.

## Consequences

- Reversing identical observation rows changes neither run nor result hash.
- No real run migration is required; Phase 0 has not produced product Evidence.
- Raw-run privacy has an executable repository default instead of documentation
  alone.

