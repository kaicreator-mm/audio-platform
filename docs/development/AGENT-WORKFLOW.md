# Coding Agent Workflow

## 每个 Task

```text
read Task
→ read current code/tests
→ read only the L3 minimum reference pack
→ write/confirm tests
→ freeze/confirm contract
→ implement
→ failure handling
→ targeted validation
→ architecture validation
→ task completion report
→ stop
```

## Low-cost model rules

- 一次一个 Task。
- 不自动启动下一个 Task。
- 不猜外部 contract。
- 不大规模“顺手重构”。
- 不弱化 test。
- 不新增第二套 infrastructure。
- 不把目标文档当 current implementation。
- 不从第三方项目复制 license-incompatible code。
- 不把开源项目中的音频参数当 universal rule。

## Strong model intervention

主要用于：

- Contract Freeze
- architecture conflict
- failed release gate triage
- P0/P1/P2 closeout
- P3 start decision

## Completion report

必须报告：

1. files changed
2. contract changed
3. tests run/results
4. architecture invariant
5. tests not run
6. reference files actually read
7. license judgment
8. risks/follow-ups
