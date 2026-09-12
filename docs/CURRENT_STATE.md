# 当前源码状态 — v1.6.0 baseline

日期：2026-09-12

## 状态结论

当前仓库已经从 v1.5 Harness P0 基线演进为 **v1.6.0 Standalone Audio Capability Baseline**。
当前状态唯一来源为 `docs/implementation/v1.6/STATUS.md`。

v1.6 PRD 定义的 P0–P3 foundation scope 已落到源码；未完成的内容主要是需要 GPU、模型权重、
真实 PostgreSQL/S3、浏览器或许可证决策才能产生的外部证据，统一放在 `LOCAL_TASK_PACK.md`。

## Runtime

默认完整运行路径：

- SQLite；
- local filesystem；
- durable DB jobs；
- local bounded executor / DB polling worker；
- no Redis/RQ；
- PostgreSQL / S3 optional；
- Playwright optional browser smoke。

最新数据库 migration：`0021_standalone_job_runtime`。

## Domain Harness

已实现：

- Registry / Compiler / Resolver；
- immutable Snapshot / alias pinning / alias audit；
- Rule / Form deterministic runtime；
- AI Runtime explicit port + fake；
- Source Inspection / Delivery QC seed Harness；
- Replay；
- minimal Workbench。

## Audio Capability layer

新增 `packages/audio-providers` 和通用 Capability Registry。

当前可执行/可发现 provider 详见 `implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md`。
Provider 缺失、模型缺失、许可证未接受必须显式显示 availability，不能自动假定可用。

## Professional execution

新增 `packages/audio-production`：

- AudioOperation / ContextSnapshot；
- ActionPlan / ActionStep；
- DecisionPacket；
- deterministic + AI Runtime planner seam；
- CapabilityExecutor；
- A/B comparison contracts；
- professional workflow vocabulary；
- benchmark contracts；
- governed evolution ports/fakes；
- Creative Harness foundation contracts。

## Validation in this workspace

实际执行：

- Harness suite: **513 passed / 6 skipped**；
- Internal App suite: **165 passed / 10 skipped**；
- E2E suite: **5 passed / 1 skipped**；
- other root/core suite: **295 passed**；
- `python -m compileall`: PASS；
- SQLite Alembic fresh DB -> HEAD (`0021_standalone_job_runtime`): PASS；
- `uv lock --check`: PASS；
- OpenAPI snapshot drift: PASS；
- unique Python total: **978 passed / 17 skipped / 0 failed**。

Skipped 项主要是明确 opt-in 的 PostgreSQL / browser / environment gates。

v1.6 本地验证（run `20260912-2340`，LOCAL-00..16）已在本地完成闭环：全量 `pytest -q` **969 passed / 0 failed / 27 skipped**，Vitest 63/63，全部 closeout 门通过；Pedalboard/Essentia 判 NOT_ADOPTED（GPL/AGPL），allin1 在 Windows 上 BLOCKED（`music.structure.allin1` 保持 MISSING_DEPENDENCY），demucs/torchcrepe/basic-pitch 保持 `requires_model`，GPU 轴无硬件未测，LOCAL-15 人工听评 scorecard 仍 PENDING（详见 `docs/implementation/v1.6/STATUS.md` 与 local-validation/EVIDENCE-INDEX.md）。

当前容器无法联网且没有 ruff/pnpm 可执行环境，因此以下必须在本地完成：

- `uv sync --locked`；
- Ruff / Pyright；
- frontend pnpm Vitest + build；
- optional PostgreSQL integration；
- optional Playwright browser smoke；
- heavy/model provider benchmarks。

这些项目没有被伪装成已通过，见 `LOCAL_TASK_PACK.md`。
