# Audio Platform v1.5.0 — L2 Architecture Evidence Research

## 1. 总结

L2 结论是：**不需要为了 Domain Harness 建设第二套平台基础设施。**

最合适的架构是：

> PostgreSQL-backed versioned Domain Harness Registry + immutable compiled snapshots + progressive resolver + typed deterministic rules + schema-driven structured forms + existing Job/Evidence/Eval-based replay/shadow + asynchronous Cairn/dx evolution loop.

这与当前 v1.4 的代码连续性最好，也最利于低成本模型并行实现和后续 Hidden Validation。

---

## 2. Agent Skills：借鉴 progressive disclosure，但不把 Markdown 当执行真相

Agent Skills 使用版本化目录、metadata、instructions、references、scripts，并采用：

1. Discovery
2. Activation
3. Execution

的 progressive disclosure。

参考：

- https://github.com/agentskills/agentskills
- https://github.com/agentskills/agentskills/blob/main/docs/specification.mdx

Audio Harness 采用：

- metadata discovery；
- task/context filtering；
- selected primitive activation；
- reference/examples 按需加载。

不采用：

- free-form `SKILL.md` 作为唯一 runtime contract；
- 任意脚本直接成为生产规则。

---

## 3. Backstage / JSON Schema：Form 应是 Schema 驱动，而不是 LLM 生成 UI

Backstage Software Templates 证明了：

- JSON Schema 定义输入；
- 多步骤表单；
- custom field；
- review-before-run；
- 条件输入；
- 确定性前端渲染。

参考：

- https://backstage.io/docs/features/software-templates/writing-templates/
- https://backstage.io/docs/features/software-templates/writing-custom-field-extensions/
- https://json-schema.org/draft/2020-12

因此 FormSpec 分离为：

```text
FormSpec
├── data_schema
├── presentation
├── recommendations
├── reasons
└── risks
```

服务器负责权威 validation；前端只能渲染白名单组件。

---

## 4. OPA / Cedar / CEL：借鉴 Policy-as-Code 原则，不直接部署完整 Policy Server

OPA 提供成熟模式：

- policy 与业务代码分离；
- bundle revision；
- decision log；
- policy unit tests / coverage；
- versioned bundle。

Cedar 强调 schema-based validation。

CEL 提供安全、non-Turing-complete、只访问宿主输入的表达式思路。

参考：

- https://www.openpolicyagent.org/docs/management-bundles
- https://www.openpolicyagent.org/docs/management-decision-logs
- https://www.openpolicyagent.org/docs/policy-testing
- https://docs.cedarpolicy.com/policies/validation.html
- https://cel.dev/

L2 决定：

P0 使用 **typed JSON Rule AST + deterministic server evaluator**。

禁止：

- `eval`
- `exec`
- arbitrary JS/Python
- filesystem/network access

P0 不引入 OPA/Cedar server；CEL 仅作为未来安全表达式层候选。

---

## 5. MLflow Registry：Harness 发布采用 immutable version + mutable alias

MLflow Model Registry 的 version / alias / tag / validation 状态非常适合作为 Harness Registry 的参考。

参考：

- https://mlflow.org/docs/latest/ml/model-registry/
- https://mlflow.org/docs/latest/ml/model-registry/workflow/

Audio Harness 采用：

```text
HarnessPackage
 └── HarnessVersion (immutable)

Alias:
- active
- shadow
- candidate
```

Audio Operation：

```text
active alias
  ↓ resolve once
concrete HarnessVersion
  ↓ compile/verify
HarnessSnapshot
  ↓ pin
AudioOperation
```

Alias 后续变化不得影响正在运行的 Operation。

---

## 6. OpenLineage / OpenTelemetry：Evidence 应记录完整执行链

借鉴 OpenLineage Run / Job / Input / Output / Execution Parameters 和 OpenTelemetry trace/span/link 模式。

参考：

- https://openlineage.io/docs/spec/facets/
- https://openlineage.io/docs/spec/facets/run-facets/execution_parameters/
- https://opentelemetry.io/docs/specs/otel/trace/api/

不引入新的 lineage backend。

扩展现有 Evidence：

```text
AudioOperationEvidence
├── operation_id
├── trace_id
├── harness_snapshot_id
├── ai_runtime_operation_id
├── inputs
├── observations
├── decisions
├── tool_calls
├── outputs
├── validations
├── human_overrides
└── outcome
```

---

## 7. 真实音频 Agent：Tool 与 Domain Method 必须分层

`mthines/reaper-mcp` 已经把：

- tools
- mix skills
- plugin knowledge
- genre knowledge
- workflows
- lessons
- A/B snapshot
- Analyze → Reason → Act → Verify

分开。

`Organisk/claude-music` 也形成了：

- production skills
- quality gates
- audio QC
- source verification
- mastering workflow

参考：

- https://github.com/mthines/reaper-mcp
- https://github.com/Organisk/claude-music

Audio Platform 在此基础上再增加：

- typed primitive；
- provenance；
- immutable version；
- replay；
- shadow；
- rule lifecycle；
- Cairn/dx governed evolution。

---

## 8. Target Architecture

```text
                  Cairn
          Knowledge / Provenance
                     │
          async KnowledgeBinding
                     ↓
                dx-service
       Conflict / Generalization
                     │
              HarnessProposal
                     ↓
┌─────────────────────────────────────────┐
│              Audio Platform             │
│                                         │
│ Harness Registry / Version / Snapshot   │
│                 │                       │
│       Compiler / Resolver               │
│                 │                       │
│        AudioOperation Planner           │
│          │               │              │
│       FormSpec        Rule Eval          │
│          │               │              │
│        Human          Guard/Gate         │
│          └───────┬───────┘              │
│                  ↓                      │
│              AI Runtime                 │
│                  ↓                      │
│        Audio Tools / DSP / Models       │
│                  ↓                      │
│       Validation / Evidence / Eval      │
└──────────────────┬──────────────────────┘
                   └────────→ Cairn
```

---

## 9. Runtime Critical Path

生产关键路径只能依赖本地可用的 ACTIVE Harness：

```text
Goal
→ Context Builder
→ Local Harness Registry
→ Resolve + Pin Snapshot
→ Rule/Constraint Precheck
→ Structured Human Gate
→ AI Runtime
→ Tool Execution
→ Validation
→ Evidence
```

禁止：

```text
每次 AudioOperation
→ 同步 Cairn
→ 同步 dx-service
```

Cairn/dx 临时不可用时，最后一个 ACTIVE Harness 仍然必须可执行。

---

## 10. Authoring / Runtime Separation

Authoring State 可以包含：

- rich relations
- notes
- source bindings
- proposals
- review metadata

Runtime Snapshot 只包含：

- resolved primitive
- resolved rules
- tool requirements
- input/output schemas
- validation
- provenance refs
- content hash

---

## 11. Compiler

Compiler 必须：

1. schema validate；
2. resolve dependencies；
3. reject cycles；
4. resolve references；
5. validate rule AST；
6. validate tool capability；
7. validate provenance requirement；
8. canonical serialize；
9. content hash；
10. persist immutable snapshot。

---

## 12. Resolver / Progressive Disclosure

Stage 1：deterministic filtering

- task kind
- scope
- asset type
- required capability
- precondition
- risk level

Stage 2：AI-assisted selection

只有在 deterministic filter 后剩余多个同样合法候选时，才允许 AI Runtime 进行语义选择。

LLM 不得直接从整个 Harness Corpus 自由挑选。

---

## 13. Replay / Shadow

Replay：

- 复用现有 Eval / Evidence / Job；
- 不新建 workflow engine；
- 使用与 production 相同的 planner/evaluator dry-run 路径。

Shadow：

- 对 candidate rule/harness 运行非破坏性决策；
- 默认不调用 destructive audio tool；
- 记录 active/shadow disagreement；
- 特殊需要实际音频输出时使用 sandbox Version。

---

## 14. Cairn / dx-service

Cairn：

- knowledge source
- assertion
- relation
- provenance
- version
- evidence

dx-service：

- conflict reasoning
- applicability refinement
- generalized pattern
- candidate rule
- candidate harness revision

两者输出到 Audio Platform 后都只能形成 **Proposal**。

不能直接 mutate ACTIVE Harness。

---

## 15. AI Runtime

Audio Platform 只提交：

- Goal
- Audio Context
- pinned Harness Snapshot
- Allowed Capabilities
- Evidence
- Output Schema

AI Runtime 负责：

- model selection
- weak/strong
- critic
- judge
- consensus
- escalation

如果仓库没有真实 AI Runtime contract：

**实现 Port + Fake Adapter + Contract Test，不猜 endpoint。**

---

## 16. Explicitly Deferred

v1.5 P0–P2 不引入：

- Neo4j
- Temporal
- Kafka
- LangGraph
- OPA sidecar
- Cedar service
- OCI Harness Registry
- arbitrary rule scripts
- public Harness marketplace

---

## 17. L2 Final Gate

L2 通过的前提是后续实现遵守：

- immutable version
- pinned snapshot
- deterministic rules
- schema-driven forms
- asynchronous knowledge evolution
- existing Job/Evidence/Eval reuse
- Strangler migration
- AI Runtime boundary
