# P0-00 — Baseline Freeze & Task Guard

- **Phase**: P0
- **Status**: TODO
- **Depends on**: 无
- **Parallelization**: Root task

## Goal

建立 v1.5 可复现 baseline 和任务边界。

## Deliverables

- 记录 HEAD/runtime/lockfile identity
- 记录 focused/full/integration 测试入口
- 记录现有 Song/Asset/Analysis/Version/Job/Evidence/QC/Generation baseline
- 建立 STATUS 与 task-scope guard

## Tests / Validation

- 运行当前可执行核心测试
- 记录 skips/环境依赖

## Acceptance Criteria

- baseline 可复现
- 无产品行为变化
- 后续任务有唯一 STATUS 来源

## Do Not

- 不要重构业务代码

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### Task-specific Do / Don't
- 优先锁定现有 test commands 与 architecture gates；不要通过删/skip 测试制造绿色。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。

## Current source snapshot blocker — 2026-09-11

The uploaded source snapshot is based on `master` / `0a70f20fa7546f1e40e9c719fc3bdff1cc7a3e98`,
but its working tree deletes:

- `packages/adapters/src/adapters/runtime/__init__.py`
- `packages/adapters/src/adapters/runtime/health.py`
- `packages/adapters/src/adapters/runtime/settings.py`

while current `ops-api`, `worker`, and tests still import `adapters.runtime`.

This is a **real semantic blocker**, not line-ending noise. Before v1.5 implementation proceeds, either:

1. restore the shared runtime package from the v1.4 baseline; or
2. replace it with an explicitly reviewed equivalent contract and update all imports/tests atomically.

Do not paper over this with PYTHONPATH, installed stale packages, or test skips.
