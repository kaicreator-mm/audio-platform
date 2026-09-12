# P0-14 — Harness Replay Foundation

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/replay.py`
  (`ReplayRun`/`ReplayCase`/`ReplayDiff` + `run_replay`, zero dependencies) and
  `apps/worker/src/audio_platform_worker/harness_replay/` (`payload`/`snapshots`/`runner`) with
  RQ task `apps/worker/src/audio_platform_worker/tasks/harness_replay.py` reusing the existing
  jobs/RQ/recovery facilities, plus seed assets under `eval/harness/cases` and `eval/harness/baselines`;
  tests `tests/test_harness_replay.py` (14) + `tests/test_harness_replay_worker.py` (15))
- **Depends on**: P0-05, P0-06
- **Parallelization**: Wave3

## Goal

复用现有 Job/Eval/Evidence 建立 Harness replay。

## Deliverables

- ReplayRun/Case/Diff
- durable worker job
- production evaluator/planner dry-run reuse
- baseline vs candidate report

## Tests / Validation

- retry/recovery
- version pin
- reproducibility
- seeded regression detection

## Acceptance Criteria

- 不创建第二个 workflow engine
- replay 不修改 production asset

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
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 3. Core Implementation
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `RQ` — rq/rq @ `861fbecaa85a4817a4e13afcd70927f89e4644c2` · BSD-style 2-clause · tests/test_retry.py; tests/test_worker.py; tests/test_results.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### Task-specific Do / Don't
- 复用 existing durable job + reconciliation；Replay 使用 production evaluator/planner dry-run。
- Replay 输入必须 pin candidate snapshot，不用 mutable alias。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
