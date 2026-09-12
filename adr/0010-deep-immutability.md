# ADR-0010: Deep immutability for anything carrying provenance

Status: accepted

## Context

`@dataclass(frozen=True)` blocks rebinding an attribute and nothing else. Every
provenance-bearing type held a plain `dict`:

```python
op.parameters["gain"] = 2  # worked, silently
```

The consequence was not cosmetic. `AnalysisArtifact.cache_key` was computed from
`parameters`, so mutating a stored artifact changed its own key while the store
still indexed the old one — a record advertising itself as immutable corrupting
the index pointing at it. Since these are the same types that carry provenance,
the credibility of provenance was fictional.

## Decision

`freezing.freeze()` recursively converts to `FrozenMapping` / tuple / frozenset,
accepting only JSON-ish scalars. Frozen dataclasses call `freeze_fields()` in
`__post_init__`.

Callers still pass ordinary dicts and lists — freezing happens on the way in, so
no adapter has to change how it builds arguments.

Applied to: `TransformOperation.parameters`, `ArtifactBlob.parameters`,
`ProviderBinding.parameters`, `ReproducibilityRecord`, `ExecutionProvenance`,
`GenerationRequest.parameters`, `FingerprintProvenance`.

## Consequence

`NotFreezable` on anything that is not representable as immutable JSON-ish data.
That is intentional: if a value cannot be serialised into a provenance record,
it has no business being in one.
