# ADR-0008: Recommendation, not routing

Status: accepted

## Context

v0.5 proposed measuring dynamic range, register extremes, mix exposure and an
"emotion intensity proxy" to decide automatically which segments need a human
performer.

That contradicts the project's own first principle — *measurement does not
understand good; the user adjudicates by ear.* A line can sit in a normal
register, at modest dynamics, buried in the mix, and still be the one line that
carries the whole song. An emotion proxy cannot see that. It would be the same
failure the design keeps warning about: mistaking the instrument panel for ears.

## Decision

`SourceRecommendation`, not `SourceRouter`. Output is
`recommended / reasons / estimated_cost / calibrated_confidence`, and a human
confirms via `decided_by_human`.

## The stronger argument for deferring

Not "we cannot do it well enough yet", but:

> **The data required to train such a router does not exist, and can only be
> produced by running the recommendation flow first.**

```
segment → machine recommendation → human decision → final quality
```

The recommendation is not a weakened router — **it is the router's data
source.** Same pattern as the amateur comparison loop accumulating preference
samples: the loop generates the data that could eventually retire it.
