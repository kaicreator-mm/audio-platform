# ADR-0004: Three-layer measurement semantics

Status: accepted

## Context

v0.4 attached a single `confidence` to every measurement. Wrong in two
directions:

* **LUFS** is algorithmically defined. `confidence: 0.98` is theatre.
* **A softmax margin is not a probability.** It becomes one only after
  calibration against held-out data *for this language*.

The counterexample that settled it: a beat tracker locked to half tempo
(92 → 46 BPM) produces an extremely **low** inter-beat variance. A
variance-derived confidence would read high while the answer is flatly wrong.

## Decision

| Field | Meaning |
|---|---|
| `raw_score` | model-internal output, never a probability |
| `calibrated_confidence` | calibrated against the Burmese eval set; requires `calibration_model` |
| `measurement_validity` | `valid` / `derived` / `unreliable` / `failed` |

Deterministic measurements carry `validity=VALID` and nothing else.

**The derived-quantity rule is a safety constraint, not a formula.** A derived
measurement may not claim higher validity than its weakest input. It does *not*
follow that two 0.8 inputs yield 0.8 — real confidence for a derived quantity is
calibrated separately.

## Bootstrapping

Phase 1 ships before any Burmese eval set exists, so
`calibrated_confidence` is necessarily `null`. The behaviour is defined
explicitly rather than left to a default:

```
calibrated_confidence is None
  → raw_score with a conservative threshold
  → the diagnosis is ADVISORY
  → it does not enter the definitive path and is not phrased by the LLM
```

Without this branch someone will quietly insert `0.9` and everyone will forget
it was invented. The failure mode being prevented: an unreliable measurement
rendered into fluent Burmese, which converts instrument error into a trust
problem.
