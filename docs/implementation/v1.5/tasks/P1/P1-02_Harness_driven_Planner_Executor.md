# P1-02 — Harness-driven Planner / Executor

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P1-01, P0-08
- **Parallelization**: P1 core

## Goal

把 resolver、rule、human gate、AI Runtime、tools、validation 串成统一执行路径。

## Deliverables

- resolve/pin
- precheck
- plan
- human gate
- tool interface
- validation transition
- execution modes

## Tests / Validation

- ADVISORY
- ASSISTED
- AUTO_WITH_GATES
- tool unavailable
- AI Runtime error

## Acceptance Criteria

- 默认 ASSISTED
- destructive step 无 gate 不执行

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py

### 2. Contract / Interface
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 5. Examples / Docs
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### Task-specific Do / Don't
- 采用 Observe/Reason/Act/Verify 思路，但 Tool call 必须由 capability allowlist 限制。
- ASSISTED 是默认 execution mode。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
