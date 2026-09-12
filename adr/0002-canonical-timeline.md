# ADR-0002: Integer sample frames are the timeline truth

Status: accepted

## Context

Earlier drafts used musical beats as the primary time reference, then moved to
absolute float seconds. Seconds are the right *exchange* format, but they are
the wrong *truth*: audio operations are ultimately integer-frame operations, and
a value that survives cut → resample → align → split → merge as a float
accumulates boundary drift.

## Decision

Three layers, explicit:

| Layer | Role |
|---|---|
| `sample_index` at a known rate | **truth** — internal, integer |
| seconds | **exchange** — cross-asset, API, display |
| beats / timecode | **view** — built on seconds, owned by verticals |

`CANONICAL_SAMPLE_RATE = 48000`. Everything is resampled before entering the
kernel; changing this constant is a migration, not configuration.

Two invariants enforced in code:

* `(start_sample, sample_rate)` always travel together; combining ranges at
  different rates raises `RateMismatch` rather than silently converting.
* All assets of one version share the canonical rate, otherwise sample indices
  across stems and master are not comparable.

`SampleRange.from_seconds()` is explicit and lossy on purpose — callers should
see where precision is spent.

## Consequences

A dubbing vertical would add `timecode` as another clock view. No structural
change. We do not implement it now.
