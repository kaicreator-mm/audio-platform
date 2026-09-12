# P1-03 — DecisionPacket / Explainability / Evidence Integration

- **Phase**: P1
- **Status**: TODO
- **Depends on**: P1-02
- **Parallelization**: P1 merge

## Goal

记录 AI/Rule/Human 的完整专业决策链。

## Deliverables

- DecisionPacket
- workflow/technique/alternatives/reason/risk/validation
- append-only operation evidence
- human override
- trace propagation

## Tests / Validation

- retry dedupe
- redaction
- replay reconstruction
- missing evidence

## Acceptance Criteria

- 不得只保存 Prompt/Answer
- 可回答为什么这么做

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 2. Contract / Interface
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `OPENLINEAGE` — OpenLineage/OpenLineage @ `9ac19298c8ef518ed10c7a3af547c8ac86c2e012` · Apache-2.0 · website/static/spec/1-0-1/OpenLineage.json; website/docs/client/python/usage.md; client/python/tests/test_http.py

### Task-specific Do / Don't
- DecisionPacket 应结构化记录 alternative/risk/validation/evidence，而非只存 chain-of-thought。
- 只保存可审计的决策摘要，不要求保存模型私有推理。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
