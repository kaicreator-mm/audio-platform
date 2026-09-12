# P0-08 — AI Runtime Port + Fake Adapter

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/ai_runtime.py` and
  `packages/adapters/src/adapters/ai_runtime/` (fake adapter); tests `tests/test_ai_runtime_port.py`,
  `tests/test_ai_runtime_port_contract.py`, `tests/test_ai_runtime_port_fake.py`)
- **Depends on**: P0-02
- **Parallelization**: Wave2

## Goal

建立 Harness-driven LLM operation 的唯一公共边界。

## Deliverables

- AIExecutionPort
- HarnessOperationRequest
- structured output
- Fake adapter
- trace/operation id propagation

## Tests / Validation

- port contract
- timeout/error mapping
- invalid structured output
- fake deterministic fixture

## Acceptance Criteria

- 不新增 provider routing/critic/judge
- 真实 contract 不明时不猜 endpoint

## Do Not

- 不要实现新的多模型 orchestration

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
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py

### 5. Examples / Docs
- `OTEL` — open-telemetry/opentelemetry-python @ `ab2267483ae402a7de09f89d999af11fa42f613b` · Apache-2.0 · opentelemetry-sdk/tests/trace/test_trace.py; opentelemetry-configuration/tests/test_tracer_provider.py

### Task-specific Do / Don't
- 真实 AI Runtime contract 不在仓库时只做 Port + Fake；不要 invent HTTP endpoints。
- 只透传 trace/operation IDs，不用 OTel 代替 Evidence。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
