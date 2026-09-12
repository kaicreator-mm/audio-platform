# P1-10 — Compatibility Strangler Cleanup

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P0-15
- **Parallelization**: 独立；避免与其它大 repository task 同时修改同文件

## Goal

利用 v1.5 新边界继续减少 LibraryService / compatibility repository。

## Deliverables

- 新增 Harness/Analysis/Evidence 调用走 scoped repos
- 迁移已有 ArtifactRepository caller
- architecture tests

## Tests / Validation

- architecture import tests
- artifact/analysis focused tests

## Acceptance Criteria

- 不做大爆炸重写
- `service.repository.*` 新增量为 0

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
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/

### 2. Contract / Interface
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/

### Task-specific Do / Don't
- 以 architecture tests 锁住 Strangler；优先迁移 ArtifactRepository 已存在 caller。
- 禁止大爆炸重写 LibraryService。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
