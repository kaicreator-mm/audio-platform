# Music & Audio Domain Harness

## 1. 目标

把人类积累的音乐创作与声音工程方法体系变成机器可执行知识，不只是提示词。

## 2. Primitive

### Workflow
专业任务的阶段顺序与 gate。

### Technique
实现某个目标的可执行处理方法。

### Pattern
常见有效模式；默认不是强制规则。

### Decision Model
基于观察、上下文和目标选择 Technique/Alternative 的方法。

### Constraint
不可违反或特定 Profile 下必须满足的限制。

### Validation
如何证明处理结果有效。

### Checklist
人工/机器检查项。

### FailureMode / Remediation / AntiPattern
错误模式、恢复方法和高风险反模式。

## 3. Creative primitives

P3 再加入：

- Alternative
- Tradeoff
- Convention
- Preference
- CreativeException

它们不能被自动当成 Rule。

## 4. Lifecycle

```text
DRAFT
→ CANDIDATE
→ COMPILED
→ REPLAYED
→ REVIEWED
→ SHADOW
→ ACTIVE
→ DEPRECATED
```

实际状态可根据 Task Contract Freeze 收敛，但必须满足：

- Proposal 不直接 ACTIVE；
- Published version immutable；
- alias 可移动；
- running operation pin concrete snapshot。

## 5. Authoring vs Runtime

Authoring 可以包含 rich relations、notes、source bindings、proposal metadata。

Runtime snapshot 只保留执行需要的 resolved primitive、rules、tool requirements、
schemas、validations、provenance refs 和 content hash。

## 6. Progressive disclosure

```text
task/context
  ↓
deterministic metadata filter
  ↓
small legal candidate set
  ↓
optional AI-assisted semantic selection
```

LLM 不允许从整个知识库自由挑选任意规则。

## 7. Domain knowledge classification

每条知识必须显式声明：

`Standard / Constraint / Rule / Technique / Heuristic / Pattern / Convention / Preference / Exception`

例如：

- ITU-R BS.1770 测量算法：Standard；
- 特定交付 Profile 的 true-peak 上限：Constraint；
- “主唱刺耳时先削 3kHz”：不能直接成为 Rule，通常只能是 Technique/Heuristic，需上下文；
- “副歌层次更厚”：Pattern/Convention；
- 制作人偏好干声：Preference。

## 8. Harness 不做什么

Harness 不是：

- Prompt library；
- Markdown skill dump；
- vector search results；
- DAW macro collection；
- provider-specific model routing；
- 一个把经验直接升级为 hard rule 的自学习脚本。
