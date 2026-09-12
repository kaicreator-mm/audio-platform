# P0-07 — Structured Form Backend Runtime

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/validation/`;
  tests `tests/test_harness_form_runtime.py`, `tests/test_harness_form_runtime_planner.py`;
  frozen contracts untouched)
- **Depends on**: P0-02
- **Parallelization**: Wave2

## Goal

建立 FormSpec 权威验证、planner boundary 和 submission。

## Deliverables

- FormSpec validator
- JSON Schema validation
- planner request/response DTO
- size/depth/sanitize guard
- submission/idempotency
- deterministic fallback form

## Tests / Validation

- malformed schema
- unknown component
- oversize
- invalid submission
- planner failure fallback

## Acceptance Criteria

- 服务器是权威 validator
- LLM 不能注入 HTML/JS

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- Backstage
- JSON Schema 2020-12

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
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite

### 2. Contract / Interface
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite

### 3. Core Implementation
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite

### 4. Failure Handling / Edge Cases
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite

### 5. Examples / Docs
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### Task-specific Do / Don't
- server validation 优先；presentation hints 不应改变业务 validation。
- planner 输出先 schema validate 后持久化/返回。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
