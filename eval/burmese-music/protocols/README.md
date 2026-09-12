# Phase-0 evaluation protocols

The checked-in `EvalSpec` records reserve paths in this directory, but their
protocols intentionally remain pending. A real run cannot PASS or produce
Evidence until the corresponding protocol is written, reviewed and loaded:

- `diagnosis-usefulness-v1.json`
- `alignment-burmese-sung-v1.json`
- `synthetic-intelligibility-my-v1.json`

Each protocol must define the complete meaning of its observations: rater
eligibility and instructions, subjective scale anchors, objective units and
calculation, reference annotations, exclusions and missing-data handling. The
review must include the relevant Burmese native-speaker/domain owners. Codex
must not create an apparently approved protocol by inventing those decisions.

After review, encode the protocol as a top-level canonical JSON object and
construct the spec protocol through `eval_harness.load_protocol(ref, root=...)`.
The strict loader rejects ambiguous JSON, freezes the parsed content and derives
`protocol_hash` with the repository's canonical encoder. There is deliberately
no API for typing a claimed hash. Any later content change produces a new hash
and therefore a new `spec_hash`; prior Evidence does not transfer.

Synthetic protocol hashes used by tests are fixture data only and never belong
in these product specs.
