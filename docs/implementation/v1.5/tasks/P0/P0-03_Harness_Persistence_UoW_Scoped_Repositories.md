# P0-03 — Harness Persistence / UoW / Scoped Repositories

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/persistence/` and
  `apps/ops-api/src/audio_platform_ops_api/persistence/` with migration
  `infra/postgres/alembic/versions/0019_harness_registry.py`; tests
  `tests/test_harness_persistence_ports.py`, `tests/test_harness_persistence_sqlite.py`,
  `tests/test_harness_persistence_postgres.py` (env-gated),
  `tests/test_harness_persistence_migration.py`)
- **Depends on**: P0-02
- **Parallelization**: Wave2，可与 compiler/rule/form/AI port 并行

## Goal

在 PostgreSQL 中实现 Harness registry，而不扩张 compatibility repository。

## Deliverables

- migrations: package/version/snapshot/alias
- scoped repository ports/adapters
- UoW exposure
- read models
- alias concurrency guard

## Tests / Validation

- repository tests
- immutable version mutation reject
- concurrent alias update
- migration tests

## Acceptance Criteria

- 版本/alias 有约束和索引
- 新代码不使用 giant repository facade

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 2. Contract / Interface
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `COSMICPY` — cosmicpython/code @ `master snapshot reviewed 2026-09-11` · NOASSERTION in GitHub metadata · chapter_04_service_layer/; chapter_06_uow/; chapter_08_events_and_message_bus/

### 3. Core Implementation
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### Task-specific Do / Don't
- 重点读 MLflow SQLAlchemy registry store + tests 的 version/alias 数据模型。
- 保留当前项目 UoW/transaction pattern，不引入 MLflow store abstraction。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
