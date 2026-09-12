# P1-06 — Professional Harness — Mixing

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P1-03
- **Parallelization**: P1 professional Harness 可并行

## Goal

建立 balance/frequency/dynamics/space/bus/automation/reference Harness。

## Deliverables

- Workflow
- Techniques
- Decision Models
- Failure Modes
- Remediations
- Constraints
- Validation
- counterexample fixtures

## Tests / Validation

- normal cases
- counterexamples
- wrong-technique guard
- missing capability
- human escalation

## Acceptance Criteria

- 知识类型/适用范围明确
- Heuristic/Pattern 不升级为 Hard Rule

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- `00_L2_ARCHITECTURE_EVIDENCE.md` 与当前源码。

## Notes

- 无。

## Completion Report Required

执行完成后必须报告：

1. 修改文件清单；
2. 新增/修改的 contract；
3. focused test 结果；
4. architecture invariant 结果；
5. 未运行测试及原因；
6. 遗留风险；
7. 是否需要修正后续 Task 定义；
8. 不得自行开始下一个 Task。

## L3 Task-level Reference Pack

> 阅读顺序：Tests → Contract/Interface → Core Implementation → Failure Handling → Examples/Docs。只读本任务最小参考集。

### 1. Tests first
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/
- `MUSIC_SKILLS` — bitwize-music-studio/claude-ai-music-skills @ `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87` · CC0-1.0 · reference/SKILL_INDEX.md; skills/mix-engineer/; skills/mastering-engineer/

### 2. Contract / Interface
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 3. Core Implementation
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/
- `PEDALBOARD` — spotify/pedalboard @ `master snapshot reviewed 2026-09-11` · GPL-3.0 · pedalboard/; tests/; documentation/

### 4. Failure Handling / Edge Cases
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 5. Examples / Docs
- `MUSIC_SKILLS` — bitwize-music-studio/claude-ai-music-skills @ `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87` · CC0-1.0 · reference/SKILL_INDEX.md; skills/mix-engineer/; skills/mastering-engineer/

### Task-specific Do / Don't
- Mixing Harness 输出 conditional techniques 和 checks，而不是固定 plugin chain。
- Genre conventions 仅作为 Pattern/Convention。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
