# v1.5 Release Gates

> 具体原子任务：`../implementation/v1.5/STATUS.md`

# Release Gates

## P0
- Harness contract schema-valid
- HarnessVersion immutable
- Operation pin concrete snapshot
- alias movement does not change running operation
- FormSpec rejects unknown component / code injection
- server validates Form submission
- Rule evaluator deterministic and I/O-free
- Replay reuses production path
- Source Inspection + Delivery QC E2E green
- AI Runtime behind explicit Port
- no compatibility repository expansion

## P1
- complete AudioOperation evidence chain
- explicit human decision points
- professional Harness packages work
- Goal-first workflow works without Chat-only interaction
- Benchmark shows measurable Harness benefit

## P2
- Proposal cannot directly ACTIVE
- Replay required before promotion
- high-risk candidate passes Shadow
- KnowledgeBinding contains provenance/version
- dx output proposal-only
- Cairn/dx outage does not block active production
- full evolution E2E passes

## P3 Start Gate
P3 only starts if:
1. P0–P2 green
2. Expert Intervention Rate improved
3. seeded regression is caught
4. no architecture blocker
5. Pattern/Rule separation tests green


## Current source gate state

P0 pre-gate blockers（`adapters.runtime`、CLAUDE/Codex invariant、clean source-package policy、
baseline freeze）均已关闭；P0-15 已完成并记录在 `../implementation/v1.5/STATUS.md`。

当前下一阶段是 **P1**。P1 不得绕过上面的 P0 invariants，P1-11 负责 Professional Harness
的 calibrated benchmark gate。
