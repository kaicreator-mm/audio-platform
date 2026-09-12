# Architecture Decisions

| ID | Decision | Status |
|---|---|---|
| A01 | PostgreSQL remains durable truth | ACCEPTED |
| A02 | Add `audio-harness` bounded context; do not rewrite platform | ACCEPTED |
| A03 | Authoring state and compiled snapshot are separated | ACCEPTED |
| A04 | HarnessVersion is immutable | ACCEPTED |
| A05 | Alias is mutable, Operation pin is immutable | ACCEPTED |
| A06 | Progressive disclosure for Harness activation | ACCEPTED |
| A07 | Typed JSON AST for rules | ACCEPTED |
| A08 | Schema-driven FormSpec + deterministic renderer | ACCEPTED |
| A09 | Replay/Shadow reuse current Job/Evidence/Eval | ACCEPTED |
| A10 | Cairn/dx are not runtime critical-path dependencies | ACCEPTED |
| A11 | AI Runtime owns generic LLM orchestration | ACCEPTED |
| A12 | New code uses explicit Port/UoW/scoped repository | ACCEPTED |
| A13 | No new graph/workflow/policy infrastructure in P0–P2 | ACCEPTED |
| A14 | Creative Harness starts only after P0–P2 quality gate | ACCEPTED |

## Hard Invariants

1. Proposal cannot directly become ACTIVE.
2. Running operation cannot follow a moving alias.
3. Rule evaluator cannot execute arbitrary code.
4. FormSpec cannot inject executable frontend code.
5. Replay uses production planner/evaluator.
6. Shadow cannot mutate production assets by default.
7. New Harness code must not expand compatibility repository usage.
8. Creative Pattern / Convention / Preference is not a Rule.
