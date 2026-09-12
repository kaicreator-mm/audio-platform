# v1.5 Scope & Non-goals

## 产品定义

Audio Platform 是 AI-native Music & Audio Production Platform。

核心不是“多一个聊天式音乐 Agent”，而是一个可执行、可版本化、可持续演化的 Music & Audio Domain Harness，
让通用 LLM 按专业人员的 Workflow、Technique、Pattern、Decision Model、Constraint 和 Validation 工作。

## v1.5 Scope

- Domain Harness Registry / Compiler / Resolver；
- structured FormSpec；
- typed deterministic Rule；
- AudioOperation；
- Evidence / Replay / Shadow；
- Goal-first UI；
- Rule-first Review；
- Professional Audio Harness；
- Cairn knowledge ingestion；
- dx-service reasoning proposal；
- AI Runtime orchestration integration；
- gated Creative Harness。

## Non-goals

P0–P2 明确不做：

- 第二套数据库；
- Neo4j；
- Kafka；
- LangGraph；
- Temporal 作为新 v1.5 runtime；
- OPA sidecar；
- arbitrary Python/JS Rule script；
- Public Harness marketplace；
- 把所有音频知识做成 Hard Rule；
- 把 genre convention 当 universal correctness；
- 重写现有 Asset/Version/Job/Evidence/Eval 基础设施；
- 在 Audio Platform 内重新实现 AI Runtime 的多模型路由/critic/judge/consensus。

## 产品杀死条件

如果 P1 Benchmark 无法证明 Harness 相比：

`Generic LLM + same tools`

在至少一个主要指标上有可重复的收益，且 Invalid Action 不恶化，则不应自动进入 P2/P3 扩张。
