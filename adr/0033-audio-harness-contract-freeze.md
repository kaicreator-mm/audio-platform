# ADR-0033: audio-harness contract freeze and dependency direction

Status: accepted
Extends ADR-0010 (deep immutability), ADR-0013 (canonical data)

## Context

v1.5 turns the Music & Audio Domain Harness into a first-class bounded context
(`packages/audio-harness`). ARCHITECTURE.md deferred the exact dependency
direction to "P0-02 Contract Freeze and a new ADR". The Harness contracts will
be consumed in parallel by persistence (P0-03), compiler/resolver (P0-04),
rule evaluator (P0-06), form runtime (P0-07), AI Runtime port (P0-08), API/UI
(P0-09..P0-11) and seed harnesses (P0-12/P0-13). Once two of those start, a
vocabulary or payload change is a cross-cutting break.

## Decision

1. **Dependency direction.** `audio-harness` depends on NOTHING: no workspace
   package, no third-party framework (FastAPI/SQLAlchemy/React/Pydantic stay
   out; `dependencies = []`). It sits beside `media-core` as a root of the
   import graph; `media-core`/`audio-kernel` do NOT know about it, and it does
   NOT know about them. Applications, worker and verticals may import
   `audio_harness.contracts` when their tasks require it.

2. **One canonical encoder.** `audio_harness.contracts.canonical` mirrors
   `media_core.canonical_data` exactly (same allow-list, same
   `sort_keys`/`separators`/`ensure_ascii` JSON, same sha256 hex) without
   importing it. Identical content hashes identically in both contexts; the
   known-answer test pins this.

3. **Versioned payload identity.** Every contract payload carries
   `"schema": "apx.harness.<name>/vN"` as its identity. Decoding is strict:
   wrong identity, unknown fields, missing required fields and authoring-only
   fields are rejected. Breaking payload changes mint `/v2` identities and bump
   `CONTRACTS_VERSION`; `/v1` is never reinterpreted.

4. **Authoring state stays out of contracts.** `notes`, `review` and
   `confidence` are dataclass fields of the authoring record but never travel
   in a contract payload, never appear in the JSON Schemas and never change a
   content hash. Registry persistence (P0-03) owns them.

5. **Type safety is structural.** The kind -> authority interlock plus
   `RULE_BEARING_KINDS` make it unrepresentable for Pattern / Convention /
   Preference / CreativeException / Heuristic / Example to bind or execute
   rules. `MissingInputPolicy` (unknown / not_applicable / fail) makes
   "missing measurement defaults to PASS" unrepresentable; `{"var": path}`
   forbids inline defaults for the same reason.

## Consequences

- Changing any frozen vocabulary, payload field, lifecycle edge or schema
  identity is a `CONTRACTS_VERSION` bump with a new ADR, never a refactor.
- The generated JSON Schemas (`CONTRACT_SCHEMAS`) let non-Python consumers
  (ops-web renderer, Hidden Validation packs) validate payloads; the Python
  dataclasses remain normative.
- Test files `tests/test_harness_contracts.py`, `tests/test_harness_rule_contracts.py`,
  `tests/test_harness_form_contracts.py` and
  `tests/test_harness_evidence_contracts.py` are the executable form of this
  decision; weakening them is a boundary violation.
