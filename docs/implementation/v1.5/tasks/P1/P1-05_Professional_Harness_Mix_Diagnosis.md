# P1-05 — Professional Harness — Mix Diagnosis

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P1-03
- **Parallelization**: P1 professional Harness 可并行

## Goal

建立 harshness/muddiness/masking/dynamics/separation 等诊断 Harness。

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
- `LIBROSA` — librosa/librosa @ `f808bac0812469049fd8167c87f45813b7d57b32` · ISC · librosa/feature/; librosa/onset.py; librosa/beat.py

### 2. Contract / Interface
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 3. Core Implementation
- `LIBROSA` — librosa/librosa @ `f808bac0812469049fd8167c87f45813b7d57b32` · ISC · librosa/feature/; librosa/onset.py; librosa/beat.py
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 4. Failure Handling / Edge Cases
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 5. Examples / Docs
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### Task-specific Do / Don't
- 诊断必须从 symptom → hypotheses → observations → minimal intervention → verify。
- 不能将频谱形状直接当 mix correctness。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
