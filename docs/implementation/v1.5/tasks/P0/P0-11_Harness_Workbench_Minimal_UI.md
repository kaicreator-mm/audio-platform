# P0-11 — Harness Workbench Minimal UI

- **Phase**: P0
- **Status**: DONE (implemented in `apps/ops-web/src/features/harness/`
  (`HarnessWorkbench.tsx`, `HarnessPackageDetail.tsx`, `HarnessVersionDetail.tsx`,
  `harnessWorkbenchModel.ts`, `harnessVocabulary.ts`, `harness-workbench.css`) with `/harness*`
  routes and 10 read-only harness methods in `apps/ops-web/src/api/client.ts`; tests
  `harnessWorkbenchModel.test.ts` (10) + `HarnessWorkbench.test.tsx` (10); `pnpm build` passes)
- **Depends on**: P0-09
- **Parallelization**: Wave3

## Goal

提供面向领域语义的 Harness 管理视图。

## Deliverables

- package list
- version detail
- primitive summary
- active/shadow/candidate
- version diff
- provenance summary

## Tests / Validation

- route/render
- API error
- large list behavior

## Acceptance Criteria

- 不是数据库字段/JSON dump 页面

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
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### Task-specific Do / Don't
- UI 展示领域语义与版本差异，不展示 raw JSON 作为主体验。
- 版本 alias/状态呈现可借鉴 Registry UI 概念但不复制产品布局。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
