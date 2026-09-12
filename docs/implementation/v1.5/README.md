# Audio Platform v1.5.0 — L2 Implementation Task Pack

本任务包基于：

1. 当前 `audio-platform-codex` v1.4 源码/文档审计；
2. `Audio_Platform_PRD_v1.5.0_Music_Audio_Domain_Harness_CN.md`；
3. L2 Architecture Evidence Research；
4. 当前 monorepo + FastAPI + React + PostgreSQL + Redis/RQ + S3/SeaweedFS + Evidence/Eval 基线。

## L2 Verdict

**PASS / Proceed**

实现策略不是重写 Audio Platform，而是在现有平台中新增一个清晰的 **Music & Audio Domain Harness bounded context**，并复用已有 Asset / Analysis / Version / Job / Evidence / Eval / QC 体系。

## 核心架构结论

- PostgreSQL 继续作为 durable truth；
- 不新增 Neo4j / Temporal / Kafka / LangGraph / OPA sidecar；
- Harness authoring state 与 immutable runtime snapshot 分离；
- Harness version immutable，alias 可移动；
- 每个 Audio Operation 在开始时 resolve alias 一次并 pin snapshot；
- Harness 采用 progressive disclosure；
- Rule 使用 typed JSON AST + deterministic server evaluator；
- Form 使用 schema-driven FormSpec + deterministic React renderer；
- Replay / Shadow 复用当前 Job + Eval + Evidence；
- Cairn / dx-service 通过异步 Proposal 进入演化闭环，不进入生产关键路径；
- AI Runtime 是唯一 generic LLM orchestration 边界；
- v1.5 新用例不得继续扩张 `LibraryService` / compatibility repository；
- Creative Harness 只有在 P0–P2 的 Benchmark 和 Regression Gate 通过后才启动。

## 执行建议

按 `03_TASK_DAG.md` 的 Wave 执行。

同 Wave 且无依赖冲突的任务可以交给低成本模型并行。Contract 任务必须先合并，再执行依赖任务。

Strong model 主要介入：

- Contract Freeze
- Architecture Conflict
- Failed Gate Triage
- P0/P1/P2 Closeout
- P3 Start Decision

本包是 **L2 Task Pack**，并未替代后续 L3 Task-level Reference Pack。


## L3 Extension

本包已为全部 **46 个 Task** 增加 Task-level Reference Pack，遵循：

```text
Tests
→ Contract / Interface
→ Core Implementation
→ Failure Handling
→ Examples / Docs
```

并增加：

- `07_L3_REFERENCE_CATALOG.md`
- `08_L3_REFERENCE_USAGE_POLICY.md`
- `l3_task_reference_matrix.csv`
- `l3_task_reference_matrix.json`

外部代码没有被复制进本包；参考固定到 commit/path。GPL/许可证不明确代码明确标为 Design-only。

Hidden Validation Pack **不在本 ZIP 内**，必须单独保存。
