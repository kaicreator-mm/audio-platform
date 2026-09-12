# ADR Index Guide

现有正式 ADR 位于仓库根 `adr/`，并以 `adr/README.md` 为索引。

## v1.5 不应回写旧 ADR

以下属于新 v1.5 的 expensive-to-reverse decisions，实施时应新增 ADR（编号从现有 0032 之后继续）：

- Domain Harness package / bounded-context boundary
- HarnessVersion / Snapshot immutability
- alias resolve-once + operation pinning
- typed Rule AST / evaluator semantics
- FormSpec security boundary
- AudioOperation lifecycle
- Rule Proposal → Replay → Review → Shadow → Active
- Cairn KnowledgeBinding contract
- dx-service proposal-only authority
- AI Runtime public integration boundary
- Creative Pattern / Preference / Exception 与 Rule 的类型隔离

L2 `01_ARCHITECTURE_DECISIONS.md` 是 ADR 候选集合，不等于已经接受的 ADR。
