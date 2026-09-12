# P3-04 — Sound Design Harness

- **Phase**: P3
- **Status**: TODO
- **Depends on**: P3-01
- **Parallelization**: 与 P3-02/P3-03 并行

## Goal

建立 Timbre/Texture/Space/Dynamics 技术与模式。

## Deliverables

- techniques
- goal-driven decisions
- tool capability mapping
- A/B validation

## Tests / Validation

- tool unavailable
- creative distortion exception
- reversible execution

## Acceptance Criteria

- destructive operation 仍需 gate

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
- `PEDALBOARD` — spotify/pedalboard @ `master snapshot reviewed 2026-09-11` · GPL-3.0 · pedalboard/; tests/; documentation/

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `PEDALBOARD` — spotify/pedalboard @ `master snapshot reviewed 2026-09-11` · GPL-3.0 · pedalboard/; tests/; documentation/
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 4. Failure Handling / Edge Cases
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 5. Examples / Docs
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### Task-specific Do / Don't
- Sound Design 可利用 effect-chain/tool capability 概念；GPL 实现禁止复制。
- creative distortion 是正例反例都需要的 Hidden Validation。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
