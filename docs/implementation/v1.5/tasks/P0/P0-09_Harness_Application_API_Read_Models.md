# P0-09 — Harness Application API & Read Models

- **Phase**: P0
- **Status**: DONE (implemented in `apps/ops-api/src/audio_platform_ops_api/application/harness/`
  (`service.py` registry/version/alias/snapshot use cases, `registry.py` `BoundHarnessRegistry` +
  `SqlAliasAuditLog`, `errors.py`), `apps/ops-api/src/audio_platform_ops_api/routes/harness.py`
  (11 endpoints under `/api/harness`) and migration
  `infra/postgres/alembic/versions/0020_harness_alias_audit.py` (append-only alias audit table +
  PG trigger); read models reuse `persistence/harness_read_models.py`; OpenAPI snapshot and
  ops-web client regenerated; tests `tests/test_harness_api.py` (18, incl. AST-level layering
  checks that transport never touches repositories / no service locator))
- **Depends on**: P0-05
- **Parallelization**: Wave3

## Goal

提供 registry/version/alias/snapshot 应用用例与 API。

## Deliverables

- list/detail
- compile
- resolve
- promote alias with guard
- OpenAPI
- read models

## Tests / Validation

- API focused
- OpenAPI drift
- invalid promotion
- audit

## Acceptance Criteria

- transport 不直接访问 repository
- 不通过 LibraryService service locator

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### Task-specific Do / Don't
- API 层保持 transport → use case → port/UoW。
- alias promotion 必须走应用服务 guard，不允许 CRUD 直接 update。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
