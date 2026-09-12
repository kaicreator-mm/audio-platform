# ADR-0014: A capability claim cites evidence, not a string

Status: accepted

## Context

Several places once carried a claim that something had been validated as a
free-form string anyone could type: a benchmark run id, calibration source, or
provider spike reference. That made an unmeasured checkpoint look exactly like
a measured one.

The shared replacement is `media_core.Evidence`. Current capability-bearing
fields are typed accordingly:

```
ProviderBinding.benchmark_evidence
Calibration.source_evidence
DiagnosticPolicy.source_evidence
GenerationCapabilities.verified_by_spike
```

The synthetic-voice case was the sharpest: even genuine evidence for the wrong
experiment (for example diagnosis usefulness) must not approve a voice model.
That vertical therefore also binds evidence to the expected eval spec and exact
provider/model/checkpoint/mode candidate.

## Decision

`media_core.Evidence` carries `spec_id`, `run_id`, `candidate`, `dataset_hash`,
`result_hash` and `passed`. `GateResult.as_evidence()` builds it from a real
run; `Evidence.verify(results)` recomputes the hash.

`require_evidence()` refuses `None` and refuses a failed run.

## Honest limits

This does not make fabrication impossible in a dynamic language. It makes the
claim **auditable**: the hash is derived from actual metric results, so a
fabricated Evidence can be detected by recomputing it, and a reviewer can see at
a glance whether a binding cites something real.
