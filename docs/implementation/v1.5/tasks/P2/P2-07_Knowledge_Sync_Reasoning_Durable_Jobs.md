# P2-07 — Knowledge Sync / Reasoning Durable Jobs

- **Phase**: P2
- **Status**: TODO
- **Depends on**: P2-05, P2-06
- **Parallelization**: Worker task

## Goal

复用当前 durable Job/RQ 实现知识同步与 reasoning proposal。

## Deliverables

- knowledge sync job
- reasoning proposal job
- retry/backoff
- dedupe/idempotency
- reconciliation

## Tests / Validation

- worker crash/retry
- duplicate
- Cairn outage
- dx outage

## Acceptance Criteria

- 不创建第二套 queue/scheduler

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py

### 5. Examples / Docs
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py

### Task-specific Do / Don't
- 复用 durable job/reconciliation/idempotency。
- Cairn/dx outage 应进入 retry/deferred，不污染 ACTIVE。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
