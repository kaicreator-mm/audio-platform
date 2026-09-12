# ADR-0019: Evidence authorizes only an exact declared requirement

Status: accepted
Extends ADR-0014 and ADR-0017
Supersedes ADR-0016 for synthetic-voice candidate identity

## Context

`Evidence` made a passed run auditable, but several permission boundaries only
checked `passed=True`. A diagnosis calibration, production checkpoint, or QC
threshold could therefore cite an unrelated successful experiment. Synthetic
voice compared the benchmark candidate to a delimiter-concatenated provider
string that omitted the use case, so guide-vocal evidence could approve a lead
vocal and crafted field values could collide.

These checks turn experimental results into durable product permission. Their
identity contract is expensive to change after real Evidence exists.

## Decision

`media_core.EvidenceRequirement` is the shared exact authorization tuple:

```text
spec_id + spec_hash + candidate
```

It first requires a passed `Evidence`, then compares all three fields exactly.
`DiagnosticPolicy`, `Calibration`, and every non-placeholder
`ProviderBinding` must carry a requirement and matching Evidence. A
`ProviderBinding` candidate is derived with the canonical encoder from registry
capability kind, profile, implementation, checkpoint, and parameters; a caller cannot authorize a
different binding by choosing a convenient candidate string. Only the explicit
`PENDING_BENCHMARK/PENDING_BENCHMARK` registry placeholder may exist without
benchmark evidence.

Synthetic-voice candidates use a namespaced canonical digest of a structured
payload containing language, provider, model, checkpoint, mode, and use case.
The `UseKey` exposes the corresponding `EvidenceRequirement`, and approval uses
that single comparison path. This binds use case and removes delimiter
ambiguity while keeping eval-harness candidate strings opaque.

## Rejected alternatives

- **Check only `passed`:** proves that something passed, not that the claimed
  binding or policy was evaluated.
- **Check `spec_id` without `spec_hash`:** a same-ID rule change could transfer
  old permission.
- **Let each consumer write ad-hoc comparisons:** repeats the exact class of
  omission found in review.
- **Keep a readable delimiter-concatenated voice candidate:** provider-controlled
  fields can contain delimiters, and the old form omitted use case.
- **Infer a production binding's benchmark spec:** the repository has no honest
  value to infer before the real benchmark is declared.

## Consequences

- Existing fixture policies and bindings must declare test-only requirements.
- Real policies and production bindings remain blocked until their exact spec,
  spec hash, candidate, and passed Evidence are known.
- Synthetic-voice candidate IDs change before any real Phase-0 Evidence exists.
- Counterexamples live in `tests/test_regressions.py`.
