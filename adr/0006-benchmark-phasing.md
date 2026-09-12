# ADR-0006: When each benchmark can run

Status: accepted

## Context

Separation, F0 and alignment should all be benchmark-driven rather than pinned
to a named model — checkpoints iterate faster than architectures. But **all
three benchmarks need a Burmese eval set, and that eval set is itself the output
of phases 0–1.** They cannot all run up front.

## Decision

Build the abstraction now; run the benchmark when data exists.

| Capability | Phase 0 | Later |
|---|---|---|
| **Alignment** | **runs** — 10–20 hand-labelled sung Burmese clips is enough, and the answer determines the phase-2 design | — |
| **Synthetic voice intelligibility** | **runs** — shares the same clips and raters as alignment, so cost overlaps | — |
| Separation | register `SeparationProfile`, pick a sane default | benchmark in 1.5 |
| F0 | register `F0Estimator`, pin nothing | benchmark in 1.5 |

Justification for deferring the latter two: **phase 1 covers mix and structure
only, and depends on F0 not at all.** Separation quality affects exactly one
metric (`vocal_to_inst_db`), which ships as a derived, advisory measurement
anyway under ADR-0004.

Every binding carries `benchmark_evidence`. A checkpoint chosen without one is an
opinion; `profiles.unresolved_profiles()` reports which bindings are still
`PENDING_BENCHMARK` and the CLI surfaces it.

Structure analysis is likewise a parity spike, not a pin: the packaging and
deployment cleanliness of a candidate weighs unusually heavily for a two-person
team, so it is compared on output parity, speed, memory and install complexity.
