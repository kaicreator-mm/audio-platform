# P2-02 — Rule / Harness Impact Replay

- **Phase**: P2
- **Status**: TODO
- **Depends on**: P2-01, P0-14
- **Parallelization**: P2

## Goal

在历史 Evidence 上计算候选变更影响。

## Deliverables

- impacted case selection
- active/candidate diff
- disagreement metrics
- impact report

## Tests / Validation

- zero impacted
- large batch
- stale evidence
- dependency changed

## Acceptance Criteria

- Impact report 供审核，不自动当 correctness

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
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 2. Contract / Interface
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### Task-specific Do / Don't
- Impact replay 只是差异报告，不自动宣称 candidate 正确。
- 历史 Evidence selection 条件也必须版本化/记录。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
