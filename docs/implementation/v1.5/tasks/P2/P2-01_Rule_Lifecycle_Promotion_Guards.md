# P2-01 — Rule Lifecycle + Promotion Guards

- **Phase**: P2
- **Status**: TODO
- **Depends on**: P1-11
- **Parallelization**: P2 root，与 Cairn/dx port 并行

## Goal

建立 Rule Proposal/Version/Set/Exception/Impact 和受控 promotion。

## Deliverables

- lifecycle states
- RuleSetVersion
- scope/priority/conflict
- review metadata
- promotion service
- required replay/high-risk shadow guard

## Tests / Validation

- transition matrix
- immutable version
- bypass attempt
- missing replay
- high-risk without shadow

## Acceptance Criteria

- Proposal 不可直接 ACTIVE
- Rule/Pattern 类型边界保持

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
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing

### 2. Contract / Interface
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing
- `CEDAR` — Cedar Policy @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: policy schema validation

### 3. Core Implementation
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing

### 5. Examples / Docs
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `OPA` — Open Policy Agent @ `docs/current at research date 2026-09-11` · Apache-2.0 · docs: management-bundles; docs: management-decision-logs; docs: policy-testing

### Task-specific Do / Don't
- RuleVersion immutable + lifecycle state machine。
- Promotion service 是唯一 ACTIVE 入口。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
