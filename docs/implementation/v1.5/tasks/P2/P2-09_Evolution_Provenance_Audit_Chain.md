# P2-09 — Evolution Provenance & Audit Chain

- **Phase**: P2
- **Status**: TODO
- **Depends on**: P2-05, P2-06, P2-08
- **Parallelization**: 与 UI 后续优化可并行

## Goal

建立 Knowledge → Reasoning → Proposal → HarnessVersion → Operation 的完整链路。

## Deliverables

- binding IDs
- trace IDs
- source version
- reasoning operation ref
- promotion actor/reason
- version diff summary

## Tests / Validation

- trace reconstruction
- deprecated source
- redaction

## Acceptance Criteria

- 历史 HarnessVersion 可解释、可追溯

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
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py

### 2. Contract / Interface
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py

### 5. Examples / Docs
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py

### Task-specific Do / Don't
- 用业务 IDs 建 lineage，用 trace IDs 辅助跨服务排障。
- Source 被 deprecated 后历史解释仍需保留 immutable reference。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
