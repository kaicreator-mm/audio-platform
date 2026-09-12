# P0-02 — Freeze Domain Harness Contracts

- **Phase**: P0
- **Status**: TODO
- **Depends on**: P0-00
- **Parallelization**: Wave1 contract root

## Goal

一次冻结 Harness/Form/Rule/Evidence 的 framework-neutral contract。

## Deliverables

- HarnessPackage/Version/Snapshot
- Workflow/Technique/Pattern/DecisionModel/Constraint/Validation/Checklist/FailureMode/Remediation/AntiPattern
- Lifecycle/ExecutionMode/Risk/Appplicability
- FormSpec + allowlisted fields
- Typed Rule AST
- Evidence extension DTO

## Tests / Validation

- serialization roundtrip
- unknown primitive/widget/operator reject
- creative Pattern vs Rule separation
- schema version tests

## Acceptance Criteria

- contracts 不依赖 FastAPI/SQLAlchemy/React
- canonical serialization 稳定
- 后续任务可并行基于此 contract

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- Agent Skills
- Backstage
- JSON Schema
- OPA/Cedar/CEL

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
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite

### 2. Contract / Interface
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 3. Core Implementation
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### 4. Failure Handling / Edge Cases
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `PYJSONSCHEMA` — python-jsonschema/jsonschema @ `865c27fc3df08a082740d7743583795235fdfe81` · MIT · jsonschema/tests/test_validators.py; json/bin/jsonschema_suite

### 5. Examples / Docs
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### Task-specific Do / Don't
- 参考 skills_ref models/parser/validator 的小模型+独立 validator 结构。
- 不要把 Skill markdown frontmatter schema 原样当 Audio Harness schema。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
