# ADR-0015: Synthetic voice policy belongs to the vertical

Status: accepted
Supersedes the enforcement half of ADR-0007

## Context

Three defects converged at one call site.

**The approval did not name the provider.** `GateKey` correctly carried
provider, model, checkpoint, mode and use case — but `synthesise()` looked up the
key and then invoked whatever provider object it was handed. An approval for
provider A could be used to run provider B, verified by test.

**The approval could be fabricated.** See ADR-0014.

**Policy lived in the adapter.** Eval gates, rights and use-case rules are this
vertical's product policy. Putting them in `packages/adapters` made the platform
hold a domain decision again — the same class of error as
`Measurement.is_diagnostic_grade`.

## Decision

```
packages/adapters/tts        contract only: binding, request, result, provider_id
verticals/burmese_music/services/synthetic_voice.py
                             approval registry, rights check, identity check
```

One entry point, in this order: approval → rights → provider identity → adapter.

`SyntheticVoiceProvider.provider_id` is part of the contract precisely so the
caller can check that the object in hand is the one the approval names.

## Consequence

A second vertical writes its own policy over the same adapter. That is the
correct shape: the contract is generic, the rules are not.
