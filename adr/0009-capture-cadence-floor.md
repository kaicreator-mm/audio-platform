# ADR-0009: A floor under human session frequency

Status: accepted

## Context

A negative feedback loop hides inside voice cloning:

```
clones work well → fewer human sessions → capture stops
   → performers' voices and prevailing style drift
   → clones become progressively less current
   → but the capture cadence is already gone
```

Human sessions also carry three things cloning does not: they maintain the
relationship, they generate fresh training data, and they preserve the
"real human performance" standing that platform policy rewards.

## Decision

A **minimum session frequency** is maintained regardless of how heavily cloning
is used. Sessions are treated as capture, not only production.

`PerformanceOrder.synthetic_ratio()` is exposed and tracked as a product health
metric alongside human session frequency.

## Capture protocol

A clone's expressive range never exceeds what was captured. The protocol must
therefore span loud and soft, high and low, breathy and full, several emotional
states, and **sung and spoken separately**. This costs almost nothing on the day
and is impossible to reconstruct afterwards.

## Where cloning earns its place

| Use | Risk | Value |
|---|---|---|
| **Guide track** | negligible — never ships | high |
| **Harmonies / doubles / backing** | low | **highest** |
| Pre-session drafts | negligible | medium |
| Lead, choruses, emotional peaks | high | — use a human |

Harmony stacking is the strongest case: pop arrangement wants doubles that match
the lead's timbre anyway, and they sit back in the mix where tolerance is high.

Seams are engineered, not hoped for: cuts land only on natural boundaries, never
mid-phrase, and cloned output passes through the *same* processing chain as the
human recording — using that performer's real take as the matching reference.
