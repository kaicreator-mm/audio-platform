# P1-01 — AudioOperation Aggregate + Context Builder

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P0-15
- **Parallelization**: P1 root

## Goal

建立 Harness-driven 专业任务的一等领域对象和上下文。

## Deliverables

- Goal/Context/Snapshot/Plan/Decision/Execution/Validation state
- state transitions
- Song/Asset/Version/Analysis/QC context builder
- missing/stale measurement semantics

## Tests / Validation

- state matrix
- retry/cancel
- missing analysis
- stale analysis
- snapshot immutability

## Acceptance Criteria

- AudioOperation 是业务语义，Job 仍是执行机制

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

### 2. Contract / Interface
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### Task-specific Do / Don't
- AudioOperation 是业务 state machine，Job 是执行载体；两者不能合并。
- state transition 与 side effect 分开测试。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
