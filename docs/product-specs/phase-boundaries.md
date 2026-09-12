# Product and phase boundaries

## Current implemented baseline

当前代码基线是 v1.4 internal music operations platform，加上较早的 Phase-0/Phase-1
eval/audio-kernel scaffold。具体事实见 `../CURRENT_STATE.md`。

## Persistent empirical gates

下列 gate 不因 v1.5 Harness 设计而自动失效：

- Burmese native-speaker ratings
- alignment / synthetic-voice benchmark evidence
- exact provider/model capability evidence
- rights / consent decisions
- calibration evidence

真实数据仍由 `../exec-plans/active/0001-phase0-real-evals.md` 管理。

## v1.5 P0 — Harness Foundation

允许：

- Harness contracts/registry/compiler/resolver
- immutable snapshot + alias pinning
- typed deterministic rules
- structured FormSpec
- AI Runtime Port/Fake
- Source Inspection / Delivery QC seed Harness
- Replay foundation

不允许：

- Creative Harness
- direct Cairn/dx ACTIVE mutation
- arbitrary code rules
- new workflow/graph/policy infrastructure

## v1.5 P1 — Professional Audio Production

允许：

- AudioOperation
- planner/executor
- DecisionPacket
- Vocal / Mix Diagnosis / Mixing / Mastering / Audio Repair Harness
- Goal-first Workbench
- A/B comparison
- Harness benchmark

P1 结束必须证明 Harness 相比 `Generic LLM + same tools` 有可重复收益。

## v1.5 P2 — Governed Knowledge Evolution

只有 P1 gate 通过后：

- Rule lifecycle
- impact replay
- shadow
- Rule-first Review
- Cairn KnowledgeBinding
- dx-service HarnessProposal
- async sync/reasoning jobs
- governed promotion

## v1.5 P3 — Creative Harness

**Hard gate。**

P0–P2 未通过，不启动。

P3 才允许：

- Arrangement
- Composition
- Sound Design
- Alternative / Tradeoff
- Convention / Preference / CreativeException

即便进入 P3，Creative Pattern 也不能自动变成 Hard Rule。

## Internal intranet profile

现有 internal-app accepted contracts 继续有效，位于：

`internal-app/`

v1.5 不引入 SaaS billing/public marketplace 等无关范围。
