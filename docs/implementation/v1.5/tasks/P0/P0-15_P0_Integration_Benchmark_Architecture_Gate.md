# P0-15 — P0 Integration / Benchmark / Architecture Gate

- **Phase**: P0
- **Status**: DONE (2026-09-12)
- **Depends on**: P0-01, P0-08, P0-09, P0-10, P0-11, P0-12, P0-13, P0-14
- **Parallelization**: P0 merge gate

## Goal

完整验证 Harness Foundation。

## Deliverables

- Source Inspection E2E
- Delivery QC E2E
- Form plan/submit
- AI Runtime fake path
- snapshot pinning
- replay
- architecture audit
- benchmark skeleton

## Tests / Validation

- focused/API/UI/worker/architecture tests

## Acceptance Criteria

- P0 Release Gates 全绿
- 无 compatibility repository 扩张
- 允许进入 P1

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- `00_L2_ARCHITECTURE_EVIDENCE.md` 与当前源码。

## Notes

- 无。

## Completion Report (2026-09-12)

### 交付物与归属文件

- Source Inspection / Delivery QC / Form plan-submit / AI Runtime fake /
  snapshot pinning / replay 六条本地 E2E 链：
  `tests/e2e/test_harness_p0_gate.py`（FastAPI TestClient + SQLite profile +
  真实 worker handler 直调；5 tests）。
- 架构审计：`scripts/audit_p0_architecture.py`（facade AST surface 对比冻结
  baseline `0a70f20f` + 新增代码 facade-free 扫描，`--json` 报告输出）；
  pytest 包装与 P0 gate 判据→归属测试映射：`tests/test_p0_architecture_gate.py`。
- 基准骨架：`eval/harness/benchmark/run_benchmark.py`（四指标：规则求值吞吐、
  resolve 延迟、compile 耗时、replay 可复现性；真实测量值；报告标注
  `uncalibrated-skeleton`，无任何对比结论）；冒烟测试
  `tests/test_harness_benchmark_skeleton.py`。
- P0-11 遗留修复 1：`response_models.py` 的 `HarnessPackage` 拆为 package 行
  + `HarnessPackageEntry`（`{package, versions, aliases}` 嵌套），routes 两个
  package 端点改用新 DTO；重新生成 `apps/ops-api/openapi.json` 与
  `apps/ops-web/src/api/{generated,operations}.ts`，drift 校验通过。
- P0-11 遗留修复 2：`apps/ops-web/src/i18n.tsx` read/set locale 增加
  storage 存在性守卫；另在本机 vitest+jsdom 组合无 Web Storage 的环境下于
  `apps/ops-web/src/test/setup.ts` 安装仅缺失时生效的内存 Storage shim，
  `App.test.tsx` 原样通过（63/63）。

### P0 Release Gates 逐条结果（`docs/validation/RELEASE-GATES.md` 原文判据）

| Gate | 结果 | 归属 |
|---|---|---|
| Harness contract schema-valid | 绿 | test_harness_contracts |
| HarnessVersion immutable | 绿 | test_harness_persistence_sqlite / migration |
| Operation pin concrete snapshot | 绿 | test_harness_alias_pinning |
| alias movement does not change running operation | 绿 | alias pinning + e2e 链 4 |
| FormSpec rejects unknown component / code injection | 绿 | form contracts/runtime + e2e 链 1 |
| server validates Form submission | 绿 | form runtime + e2e 链 1 |
| Rule evaluator deterministic and I/O-free | 绿 | test_harness_rule_eval |
| Replay reuses production path | 绿 | replay + replay worker + e2e 链 5 |
| Source Inspection + Delivery QC E2E green | 绿 | e2e 链 1/2 + seed suites |
| AI Runtime behind explicit Port | 绿 | ai_runtime port* + e2e 链 3 |
| no compatibility repository expansion | 绿 | audit_p0_architecture（facade 公共面 0 增长；57 个新增生产 .py 无 facade 引用） |

### 验证数字

- `./scripts/codex-check.sh` exit 0（ruff/format/pyright/openapi+client drift/
  boundary/全量）。
- 全量 pytest：962 passed, 16 skipped, 0 failed（P0-14 基线 952/16）；
  `pytest -q --ignore=tests/e2e` 956 passed / 16 skipped；`pytest tests/e2e` 6 passed。
- `pnpm --dir apps/ops-web exec vitest run`：63/63。
- 基准骨架可运行：`uv run python eval/harness/benchmark/run_benchmark.py`
  输出真实测量（示例见 `--output` JSON：吞吐/延迟/耗时/字节级可复现均实测）。

### 遗留风险

- 基准为未校准骨架（无阈值、无与替代方案对比——P1-11 的范围）。
- resolve 延迟仅 in-memory store 档位；durable-store 档位留待校准阶段。
- seed 工程默认阈值（响度窗口/采样率/编解码白名单）仍待专家校准（P0-12/13 遗留）。

### Reference-use report

- 实际读取：仅 `INT`（本仓库当前工作树，P0-00 冻结基线 `0a70f20f` +
  P0-02..P0-14 未提交变更）；外部 L3 参考（AGENTSKILLS/MLFLOW/RJSF）本任务未拉取。
- 借鉴点：无外部借鉴；E2E/审计/基准全部复用仓库既有模式（test_harness_api
  TestClient 夹具、test_harness_replay_worker 的 handler 直调形态、
  scripts/check_ops_openapi 的 drift-gate 形态、eval/harness 既有 cases/baselines 资产）。
- License 判断：不适用（无外部代码引用）。
- 新增依赖：0（前后端均无）。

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
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `MLFLOW` — mlflow/mlflow @ `80a960a03ad691ead0f1a414a1f349d6ab18b59d` · Apache-2.0 · mlflow/store/model_registry/sqlalchemy_store.py; mlflow/tracking/client.py; tests/tracking/test_model_registry.py
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### Task-specific Do / Don't
- P0 gate 要验证不变量，不只看 HTTP 200。
- 加入 alias-race、hash-order、Form injection、Rule depth bomb 等 adversarial fixtures。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
