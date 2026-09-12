# P0-05 — Harness Alias Resolution & Snapshot Pinning

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/aliasing.py`
  (`resolve_alias` resolve-once returning an immutable `HarnessPin`, `verify_pinned_snapshot`
  reloading by `snapshot_id` only, `move_alias` CAS move + lifecycle checks + audit append,
  `RESOLVABLE_VERSION_STATUSES`, fail-closed `UnknownAliasError` / `UnresolvableVersionError` /
  `MissingSnapshotError` / `PinVerificationError`) and
  `packages/audio-harness/src/audio_harness/persistence/audit.py` (`AliasAuditEntry` /
  `AliasAuditLog` protocol / thread-safe append-only `InMemoryAliasAuditLog`, exported from
  `persistence/__init__.py`); tests `tests/test_harness_alias_pinning.py` +
  `tests/test_harness_persistence_sqlite.py` (SQLite rerun of the shared scenarios and
  lifecycle matrix), 60 passed across both files)
- **Depends on**: P0-03, P0-04
- **Parallelization**: Wave2 merge

## Goal

实现 mutable alias + immutable operation snapshot。

## Deliverables

- active/shadow/candidate alias
- resolve-once use case
- snapshot binding
- content hash verification
- alias audit

## Tests / Validation

- alias changes after operation start
- pinned operation unchanged
- concurrent resolve/update
- deprecated target

## Acceptance Criteria

- operation 不二次解析 alias
- snapshot ID 进入 Evidence

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- MLflow Registry

## Notes

- Alias audit 的 SQL 持久化表留给 P0-09 应用层接线（in-memory 适配器 `InMemoryAliasAuditLog` 已就绪）。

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

### 2. Contract / Interface
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### 3. Core Implementation
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### 5. Examples / Docs
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py

### Task-specific Do / Don't
- 重点看 alias mutation tests；Operation 必须 resolve-once。
- 数据库层增加防止 immutable version update 的硬约束/应用 guard。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
