# P2-10 — Knowledge Evolution E2E

- **Phase**: P2
- **Status**: TODO
- **Depends on**: P2-03, P2-04, P2-09
- **Parallelization**: P2 E2E

## Goal

验证真实知识演化闭环。

## Deliverables

- production evidence→knowledge candidate→dx proposal→replay→human review→shadow→active→new operation
- old operation remains old snapshot

## Tests / Validation

- happy path
- Cairn outage
- dx outage
- bad proposal
- regression
- rollback

## Acceptance Criteria

- 闭环可追溯、可回滚、可复现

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
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### Task-specific Do / Don't
- E2E 必须验证旧 Operation 仍 pin 旧 snapshot。
- 学习循环借鉴 reaper-mcp capture，但 promotion 必须经过治理。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
