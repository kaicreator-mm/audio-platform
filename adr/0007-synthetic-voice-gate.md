# ADR-0007: Synthetic voice is gated on phase 0

Status: accepted

## Context

The roadmap listed `PerformanceOrder(human/clone/tts)` in phase 2 as if all
three sources would certainly exist — while phase 0 was still busy validating
whether Burmese synthetic voice is usable at all.

Two properties make the gate real:

* non-Latin scripts remain a weak point for current systems;
* **in speech, a wrong tone is a different word.** Singing hides tone errors
  under the melody and behind fifty years of listener tolerance; speech has
  nowhere to hide. The intelligibility bar is therefore *stricter* for spoken
  Burmese than for sung Burmese.

## Decision

```
phase 0 result
   ├─ usable     → enable synthetic performance sources
   └─ not usable → PerformanceOrder is human-only; phase 2 grows no cloning
                   pipeline
```

The domain model carries `source_type` regardless — that costs nothing.

**The gate key is not the language.** Phase 0 evaluates a specific provider,
model, checkpoint, voice mode and use case. A pass for generic TTS says nothing
about cloning; a pass for a guide track says nothing about a released lead
vocal. `GateKey` carries all six, and a pass for one key does not transfer.

Enforcement lives in the service function `adapters.tts.synthesise()`, not in
each provider — an implementation that forgot to call `require()` would defeat
the gate silently.

Left ungated, phase 2 stops being "performer service" and becomes
"performer + TTS + clone + stitching + consent + QC". That expansion is exactly
what pushed the phase-2 estimate from 10–14 weeks to 12–16. Re-gating it brings
the estimate back.

## The asymmetry that matters

**Code and contract have different gates.**

| Track | Gate |
|---|---|
| Implementation | conditional on the phase-0 result |
| **Contract language** | **unconditional, in the very first performer agreement** |

Retrofitting clone consent is near-impossible and repricing is punitive. The two
tracks must not be deferred together.

## Legal note

Synthetic is not cloning. A generic synthetic voice does not require individual
consent; cloning a named person does, and old-style engagement contracts do not
cover it. `SyntheticVoiceProvider.is_clone` marks which regime applies.
