# Execution plans

复杂任务必须有 checked-in plan；v1.5 的 46 个原子任务则以
`implementation/v1.5/` 为主要执行真相。

## 何时必须建/更新 plan

- 改动两个以上 workspace distribution；
- 改 schema / immutable identity / version lineage；
- 改 Domain Harness contract；
- 改 Rule/Form security semantics；
- 引入依赖；
- 接入 Cairn/dx-service/AI Runtime；
- 需要外部 benchmark/human evidence；
- 多轮 implementation/review/test。

## v1.5 执行层级

```text
PRD
→ L2 Architecture Evidence
→ Task DAG
→ L3 Task-level Reference Pack
→ one atomic task
→ targeted validation
→ phase release gate
→ hidden validation (outside implementation repo)
```

## Active plan

v1.5 总计划：

`exec-plans/active/1500-v1.5-domain-harness.md`

持久的人类/数据 blocker：

`exec-plans/active/0001-phase0-real-evals.md`

`0003-*` 是现有 internal-app gate machinery 的兼容路径，不是新的 v1.5 feature plan。

## Required plan sections

```markdown
# <title>
Status: ready | active | blocked | complete
Owner: agent/human

## Goal
## Why now
## Scope
## Non-goals
## Source-of-truth files
## Acceptance criteria
## Work breakdown
## Validation
## Human/data blockers
## Decision log
## Results / follow-ups
```

## Rules

- 一次执行一个 atomic Task。
- Tests → Contract → Interface → Core → Failure → Docs。
- 不猜外部服务 contract。
- 任何 expensive-to-reverse decision 先写 ADR。
- 不弱化 invariant test。
- 不把 missing external validation 写成 PASS。
- Hidden Validation case 本体不得进入 implementation context。
