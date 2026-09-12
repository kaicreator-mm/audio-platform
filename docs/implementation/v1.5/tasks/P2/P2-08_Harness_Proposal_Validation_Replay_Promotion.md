# P2-08 — Harness Proposal Validation / Replay / Promotion

- **Phase**: P2
- **Status**: TODO
- **Depends on**: P2-02, P2-07
- **Parallelization**: P2 merge

## Goal

把 Cairn/dx 产生的 proposal 接入统一治理流水线。

## Deliverables

- proposal compile
- provenance checks
- replay
- human review binding
- shadow requirement
- promotion

## Tests / Validation

- missing source
- conflict
- regression
- approval race

## Acceptance Criteria

- 自动生成不等于自动发布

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
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `CANONJSON` — matrix-org/python-canonicaljson @ `086e89950738046b3d4d63fff0b8ae9d1ea1975a` · Apache-2.0 · tests/test_canonicaljson.py; src/canonicaljson/__init__.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 2. Contract / Interface
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### Task-specific Do / Don't
- Proposal 先 compile/canonicalize/replay，再可 review/shadow。
- 任何 automatic proposal 都不能跳过 evidence/provenance gates。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
