# P0-06 — Deterministic Rule Evaluator

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/rules_eval.py`;
  tests `tests/test_harness_rule_eval.py`)
- **Depends on**: P0-02
- **Parallelization**: Wave2

## Goal

实现无 I/O、无任意代码的 typed Rule AST evaluator。

## Deliverables

- evaluation context
- all/any/not/compare/exists/in
- type checking
- complexity budget
- structured result + reason trace

## Tests / Validation

- operator matrix
- type mismatch
- depth budget
- missing value
- same input deterministic
- I/O impossible

## Acceptance Criteria

- 无 eval/exec/subprocess/network/filesystem
- error fail-closed 或显式 UNKNOWN

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- OPA testing
- Cedar validation
- CEL safety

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
- `JSONLOGIC` — jwadhams/json-logic-js @ `master snapshot reviewed 2026-09-11` · MIT · logic.js; tests/tests.js
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing

### 2. Contract / Interface
- `CEDAR` — Cedar Policy @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: policy schema validation
- `CEL` — Common Expression Language @ `docs/current at research date 2026-09-11` · Apache-2.0 family implementations · cel.dev language definition / non-Turing-complete expression model
- `JSONLOGIC` — jwadhams/json-logic-js @ `master snapshot reviewed 2026-09-11` · MIT · logic.js; tests/tests.js

### 3. Core Implementation
- `JSONLOGIC` — jwadhams/json-logic-js @ `master snapshot reviewed 2026-09-11` · MIT · logic.js; tests/tests.js

### 4. Failure Handling / Edge Cases
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing
- `CEL` — Common Expression Language @ `docs/current at research date 2026-09-11` · Apache-2.0 family implementations · cel.dev language definition / non-Turing-complete expression model

### 5. Examples / Docs
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing
- `CEL` — Common Expression Language @ `docs/current at research date 2026-09-11` · Apache-2.0 family implementations · cel.dev language definition / non-Turing-complete expression model

### Task-specific Do / Don't
- 只实现 PRD 定义 operator；不支持动态注册函数。
- UNKNOWN/缺失字段行为必须显式测试，不能默认 truthy/allow。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
