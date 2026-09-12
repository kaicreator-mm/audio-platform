# P1-09 — Goal-first Production Workbench + A/B UX

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P1-03
- **Parallelization**: 与专业 Harness 并行

## Goal

把用户主流程从 module-first 改为 goal/next-action first。

## Deliverables

- active work
- recommended next action
- need human decision
- exceptions
- workflow stage
- structured form
- before/after comparison
- measurement diff
- human preference capture

## Tests / Validation

- navigation
- empty/error/stale decision
- missing comparison version
- preference persistence

## Acceptance Criteria

- 核心任务无需理解 internal Job ID
- 自然语言是补充不是唯一入口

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
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 2. Contract / Interface
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### Task-specific Do / Don't
- Goal-first 页面围绕 next action / human decision / comparison。
- 不要把 Jobs/Metrics 暴露成业务主导航。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
