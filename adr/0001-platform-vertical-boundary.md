# ADR-0001: Platform / vertical boundary

Status: accepted

## Context

The product doc committed to "the platform is extracted, not designed" and to
"no domain vocabulary in the kernel". It then placed `arrangement.py` and
`melody_core.py` inside `/kernel`, `Song` and `Catalog` in a shared `/domain`,
and a `dialogue_isolation` separation profile for a vertical that does not
exist. The principle was violated by the document that stated it.

## Decision

**The platform holds only what the first vertical has already proven generic:**
assets, versions, operations, execution records, artifacts, timeline,
provenance.

**Music capability stays in the vertical, under its own name.** `melody_core`
IS a music capability. We do not disguise it as
`constraint_slot_audio_processor` in order to satisfy a naming rule for a
hypothetical future product.

**There is no root `/domain`.** `Song`, `Catalog`, `PerformanceOrder` and
`Skeleton` live in `verticals/burmese_music/`.

**Mechanism in the platform, catalogue in the vertical.** `ProfileRegistry` and
the separation/f0/alignment protocols are platform; the profile *names* and
their bindings are registered by the vertical at import time. This ships no
surface for an absent vertical while avoiding a rewrite when one appears.

## Enforcement

**Primary: dependency direction** (`tests/test_boundary.py`). Each distribution
declares what it may import, the test walks the import graph, and it separately
asserts that every `pyproject.toml` agrees with the rule. That check failed on
first run — the CLI imported `eval_harness` and `media_core` without declaring
either.

**Secondary: vocabulary** (`tests/test_vocabulary.py`). Kept, but no longer
load-bearing. A word blacklist gave false confidence: it missed `NOTES`,
`PERFORMANCE_IMPORT`, `DIAGNOSIS` and `ORDER` sitting in core enums the whole
time. Guessing which English words are musical is not a strategy; the import
graph is objective.

The structural fix is that core no longer has those enums at all. Operation,
activity and artifact types are open `QualifiedName`s declared by verticals, so
there is nothing left to blacklist.

## Consequences

When a second vertical lands, we observe what `burmese_music` and it genuinely
duplicate, and promote that upward — from evidence, not anticipation.
